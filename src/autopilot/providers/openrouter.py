"""Small OpenRouter chat-completions adapter.

No paid fallback is selected implicitly. Provider errors are surfaced to the
orchestrator, which can pause or apply an explicitly configured fallback policy.
"""

from __future__ import annotations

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
    def __init__(self, settings: Settings, timeout_seconds: float = 45.0) -> None:
        self.settings = settings
        self.timeout_seconds = timeout_seconds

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
            raise OpenRouterError(f"OpenRouter returned HTTP {exc.response.status_code}.") from exc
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
            content = data["choices"][0]["message"]["content"]
            model = data.get("model", self.settings.openrouter_model)
        except (KeyError, IndexError, TypeError) as exc:
            raise OpenRouterError("OpenRouter response did not contain a chat message.") from exc

        if not isinstance(content, str) or not content.strip():
            raise OpenRouterError("OpenRouter returned an empty or non-text response.")

        return ChatResult(content=content.strip(), model=str(model), request_id=data.get("id"))
