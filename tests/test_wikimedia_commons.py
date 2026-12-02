import asyncio
from pathlib import Path

import pytest

from autopilot.providers.wikimedia_commons import (
    AssetDiscoveryError, CommonsCandidate, WikimediaCommonsProvider,
)


def test_commons_search_filters_unapproved_hosts_and_licenses(monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {"query": {"pages": {
                "1": {"title": "File:Good.jpg", "imageinfo": [{
                    "url": "https://upload.wikimedia.org/good.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Good.jpg",
                    "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"},
                                    "Artist": {"value": "Photographer"}}
                }]},
                "2": {"title": "File:Bad.jpg", "imageinfo": [{
                    "url": "https://example.com/bad.jpg",
                    "extmetadata": {"LicenseShortName": {"value": "All rights reserved"},
                                    "Artist": {"value": "Unknown"}}
                }]}
            }}}
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, *args, **kwargs): return Response()
    monkeypatch.setattr("autopilot.providers.wikimedia_commons.httpx.AsyncClient", Client)
    results = asyncio.run(WikimediaCommonsProvider().search("space telescope"))
    assert len(results) == 1
    assert results[0].requires_human_review
    assert results[0].license_name == "CC BY 4.0"


def test_commons_download_requires_human_approval(tmp_path: Path):
    candidate = CommonsCandidate("File:x.jpg", "https://upload.wikimedia.org/x.jpg",
                                 "https://commons.wikimedia.org/wiki/File:x.jpg",
                                 "CC BY 4.0", "Creator")
    with pytest.raises(AssetDiscoveryError, match="Human rights review"):
        asyncio.run(WikimediaCommonsProvider().download(
            candidate, tmp_path / "x.jpg", rights_confirmed=False
        ))


def test_commons_license_allowlist_excludes_noncommercial_and_no_derivatives():
    allowed = WikimediaCommonsProvider._allowed_license
    assert allowed("CC0 1.0")
    assert allowed("Public domain")
    assert allowed("CC BY 4.0")
    assert allowed("CC BY-SA 4.0")
    assert not allowed("CC BY-NC 4.0")
    assert not allowed("CC BY-ND 4.0")
    assert not allowed("All rights reserved")


def test_commons_search_rejects_malformed_json_shape(monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return ["unexpected", "list"]

    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, *args, **kwargs): return Response()

    monkeypatch.setattr("autopilot.providers.wikimedia_commons.httpx.AsyncClient", Client)
    with pytest.raises(AssetDiscoveryError, match="invalid JSON object"):
        asyncio.run(WikimediaCommonsProvider().search("test"))
