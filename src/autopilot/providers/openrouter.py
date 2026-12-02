"""Small OpenRouter chat-completions adapter.

No paid fallback is selected implicitly. Provider errors are surfaced to the
orchestrator, which can pause or apply an explicitly configured fallback policy.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

import httpx

from autopilot.config import Settings


@dataclass(frozen=True)
class ChatResult:
    content: str
    model: str
    request_id: str | None = None


class OpenRouterNotConfigured(RuntimeError):
    """Raised when an API call is requested without an API key."""


class OpenRouterError(RuntimeError):
    """Raised when OpenRouter returns an error or invalid response."""


class OpenRouterClient:
    def __init__(
        self,
        settings: Settings,
        timeout_seconds: float = 45.0,
        *,
        max_attempts: int = 3,
    ) -> None:
        if max_attempts < 1 or max_attempts > 5:
            raise ValueError("max_attempts must be between 1 and 5")
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts

    async def chat(self, prompt: str, *, system: str | None = None) -> ChatResult:
        api_key = (self.settings.openrouter_api_key or "").strip()
        if not api_key:
            raise OpenRouterNotConfigured(
                "OPENROUTER_API_KEY is not set; configure it in deployment secrets."
            )
        if any(ord(char) < 32 or ord(char) == 127 for char in api_key):
            raise OpenRouterNotConfigured(
                "OPENROUTER_API_KEY contains an invalid control character; recreate the secret without line breaks."
            )

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-Title": self.settings.openrouter_app_title,
        }
        if self.settings.openrouter_http_referer:
            headers["HTTP-Referer"] = self.settings.openrouter_http_referer

        payload = {"model": self.settings.openrouter_model, "messages": messages}
        last_empty_error: OpenRouterError | None = None
        for attempt in range(self.max_attempts):
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(
                        f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                retryable = status_code == 429 or status_code in {500, 502, 503, 504}
                if retryable and attempt + 1 < self.max_attempts:
                    retry_after = exc.response.headers.get("Retry-After")
                    try:
                        delay = min(max(float(retry_after), 0.0), 30.0) if retry_after else min(2.0 ** (attempt + 1), 20.0)
                    except ValueError:
                        delay = min(2.0 ** (attempt + 1), 20.0)
                    await asyncio.sleep(delay)
                    continue
                detail = " Retry limit reached; wait and retry later or check OpenRouter limits." if retryable else ""
                raise OpenRouterError(
                    f"OpenRouter returned HTTP {status_code}.{detail}"
                ) from exc
            except httpx.TimeoutException as exc:
                raise OpenRouterError(
                    f"OpenRouter request timed out ({type(exc).__name__})."
                ) from exc
            except httpx.RequestError as exc:
                raise OpenRouterError(
                    f"OpenRouter network error ({type(exc).__name__})."
                ) from exc
            except ValueError as exc:
                raise OpenRouterError("OpenRouter returned invalid JSON.") from exc

            try:
                message = data["choices"][0]["message"]
                content = message.get("content")
                model = data.get("model", self.settings.openrouter_model)
            except (KeyError, IndexError, TypeError, AttributeError) as exc:
                raise OpenRouterError(
                    "OpenRouter response did not contain a chat message."
                ) from exc

            # Some compatible providers return text as content blocks rather than
            # one string. Join only explicit text blocks; ignore non-text payloads.
            if isinstance(content, list):
                content = "".join(
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and isinstance(block.get("text"), str)
                )
            if isinstance(content, str) and content.strip():
                return ChatResult(
                    content=content.strip(),
                    model=str(model),
                    request_id=data.get("id"),
                )

            last_empty_error = OpenRouterError(
                "OpenRouter returned an empty or non-text response "
                f"(attempt {attempt + 1}/{self.max_attempts}, model={model}, "
                f"request_id={data.get('id', 'unknown')})."
            )
            if attempt + 1 < self.max_attempts:
                await asyncio.sleep(1.0 * (attempt + 1))

        assert last_empty_error is not None
        raise last_empty_error
