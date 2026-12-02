"""OpenRouter chat adapter with a strictly free-model fallback chain."""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from autopilot.config import Settings


FREE_FALLBACK_MODELS = (
    "baidu/ernie-5.5-flash-preview:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3.5-lightning:free",
    "recursive/flint-v1.0:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "liquid/lfm-3-1.7b:free",
)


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
        max_attempts: int = 1,
    ) -> None:
        if max_attempts < 1 or max_attempts > 5:
            raise ValueError("max_attempts must be between 1 and 5")
        self.settings = settings
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts

    def _model_chain(self) -> tuple[str, ...]:
        primary = self.settings.openrouter_model.strip() or "openrouter/free"
        if primary != "openrouter/free" and not primary.endswith(":free"):
            raise OpenRouterError(
                "Paid OpenRouter models are blocked; select openrouter/free or a model ending in :free."
            )
        configured = os.getenv("OPENROUTER_FALLBACK_MODELS", "")
        fallbacks = (
            tuple(item.strip() for item in configured.split(",") if item.strip())
            if configured.strip()
            else FREE_FALLBACK_MODELS
        )
        # Explicit fallback IDs must be free variants; never silently spend.
        # Cap the chain so one failed model cannot fan out into many quota-consuming calls.
        fallbacks = tuple(item for item in fallbacks if item.endswith(":free"))[:2]
        return tuple(dict.fromkeys((primary, *fallbacks)))

    async def chat(self, prompt: str, *, system: str | None = None) -> ChatResult:
        api_key = (
            self.settings.openrouter_api_key.get_secret_value().strip()
            if self.settings.openrouter_api_key else ""
        )
        if not api_key:
            raise OpenRouterNotConfigured(
                "OPENROUTER_API_KEY is not set; configure it in deployment secrets."
            )
        if any(ord(char) < 32 or ord(char) == 127 for char in api_key):
            raise OpenRouterNotConfigured(
                "OPENROUTER_API_KEY contains an invalid control character; recreate the secret without line breaks."
            )

        base_url = urlsplit(self.settings.openrouter_base_url)
        if (
            base_url.scheme != "https"
            or not base_url.hostname
            or base_url.username is not None
            or base_url.password is not None
            or base_url.query
            or base_url.fragment
        ):
            raise OpenRouterError(
                "OPENROUTER_BASE_URL must be an HTTPS URL without credentials, query, or fragment."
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

        models = self._model_chain()
        last_error: OpenRouterError | None = None
        for model_index, model in enumerate(models):
            payload = {"model": model, "messages": messages}
            for attempt in range(self.max_attempts):
                try:
                    async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                        response = await client.post(
                            f"{base_url.geturl().rstrip('/')}/chat/completions",
                            headers=headers,
                            json=payload,
                        )
                        response.raise_for_status()
                        data = response.json()
                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code
                    # A 429 is usually an account-wide free-tier quota/rate limit.
                    # Rotating through every free model only burns more requests and
                    # cannot bypass the shared daily quota, so stop immediately.
                    if status == 429:
                        raise OpenRouterError(
                            "OpenRouter returned HTTP 429: free-tier request limit reached "
                            "or provider rate limit active. Stopped without trying other models."
                        ) from exc
                    # A missing model ID is provider-specific; move to the next
                    # configured free model instead of aborting the whole chain.
                    if status == 404:
                        last_error = OpenRouterError(
                            f"OpenRouter model {model} was not found (HTTP 404)."
                        )
                        break
                    retryable = status in {500, 502, 503, 504}
                    last_error = OpenRouterError(
                        f"OpenRouter returned HTTP {status} for model {model}."
                    )
                    if retryable and attempt + 1 < self.max_attempts:
                        retry_after = exc.response.headers.get("Retry-After")
                        try:
                            delay = min(max(float(retry_after), 0.0), 30.0) if retry_after else min(2.0 ** (attempt + 1), 20.0)
                        except ValueError:
                            delay = min(2.0 ** (attempt + 1), 20.0)
                        await asyncio.sleep(delay)
                        continue
                    if retryable:
                        break
                    raise last_error from exc
                except httpx.TimeoutException as exc:
                    last_error = OpenRouterError(
                        f"OpenRouter request timed out ({type(exc).__name__}) for model {model}."
                    )
                    break
                except httpx.RequestError as exc:
                    last_error = OpenRouterError(
                        f"OpenRouter network error ({type(exc).__name__}) for model {model}."
                    )
                    break
                except ValueError:
                    last_error = OpenRouterError("OpenRouter returned invalid JSON.")
                    break

                try:
                    message = data["choices"][0]["message"]
                    content = message.get("content")
                    returned_model = data.get("model", model)
                except (KeyError, IndexError, TypeError, AttributeError):
                    last_error = OpenRouterError(
                        f"OpenRouter response did not contain a chat message (model={model})."
                    )
                    break

                if isinstance(content, list):
                    content = "".join(
                        block.get("text", "")
                        for block in content
                        if isinstance(block, dict) and isinstance(block.get("text"), str)
                    )
                if isinstance(content, str) and content.strip():
                    return ChatResult(
                        content=content.strip(),
                        model=str(returned_model),
                        request_id=data.get("id"),
                    )

                last_error = OpenRouterError(
                    "OpenRouter returned an empty or non-text response "
                    f"(attempt {attempt + 1}/{self.max_attempts}, model={model}, "
                    f"request_id={data.get('id', 'unknown')})."
                )
                if attempt + 1 < self.max_attempts:
                    await asyncio.sleep(1.0 * (attempt + 1))

            # Try another free provider after this model's retries are exhausted.
            if model_index + 1 < len(models):
                await asyncio.sleep(0.25)

        assert last_error is not None
        raise OpenRouterError(
            f"All configured free OpenRouter models failed ({len(models)} tried). "
            f"Last error: {last_error} Check the account-wide free request quota "
            "and provider status."
        ) from last_error
