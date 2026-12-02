# Visual asset discovery

The Wikimedia Commons provider searches image files and filters to a conservative set of
reusable license labels (CC0, public domain, CC BY, and CC BY-SA). Search results are only
candidates: metadata can be incomplete or incorrect, and license obligations vary by work
and jurisdiction. CC0/public-domain-labelled candidates are eligible for automatic selection;
other allowed licenses remain marked for human review and are not auto-selected.

Downloading requires an explicit `rights_confirmed=True` decision from the caller. The
download path is restricted to HTTPS files hosted on `upload.wikimedia.org`, raster image
formats, and a configurable byte limit. Keep the Commons file page URL, exact license,
and creator attribution with the asset. Do not remove attribution for CC BY/CC BY-SA works.

This adapter does not crawl arbitrary websites, bypass paywalls, or guarantee that a work is
free of third-party rights. It is not yet wired into an autonomous upload workflow.
