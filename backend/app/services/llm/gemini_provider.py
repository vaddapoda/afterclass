"""Google Gemini Developer API provider."""

import asyncio
from typing import ClassVar

import httpx

from app.services.llm.base import LLMError, LLMResponse


class GeminiProvider:
    RETRYABLE_STATUS_CODES: ClassVar[set[int]] = {429, 500, 502, 503, 504}
    MAX_ATTEMPTS = 3
    INITIAL_RETRY_DELAY = 2.0

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.8-flash",
        timeout: float = 300.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.timeout = timeout

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self.model

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMError(
                "Gemini API key is not configured.",
                code="llm_missing_api_key",
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        )

        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": 8192,
                "thinkingConfig": {
                    "thinkingLevel": "LOW",
                },
            },
        }

        if system_prompt:
            payload["systemInstruction"] = {
                "parts": [{"text": system_prompt}],
            }

        last_error: LLMError | None = None

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.MAX_ATTEMPTS):
                try:
                    response = await client.post(
                        url,
                        headers=headers,
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()
                    break

                except httpx.TimeoutException as exc:
                    last_error = LLMError(
                        "Gemini request timed out.",
                        code="llm_timeout",
                    )
                    last_error.__cause__ = exc

                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code

                    if status not in self.RETRYABLE_STATUS_CODES:
                        raise LLMError(
                            f"Gemini returned HTTP {status}.",
                            code="llm_http_error",
                        ) from exc

                    last_error = LLMError(
                        f"Gemini returned HTTP {status} after attempt {attempt + 1}.",
                        code="llm_http_error",
                    )
                    last_error.__cause__ = exc

                except httpx.HTTPError as exc:
                    last_error = LLMError(
                        "Could not connect to Gemini.",
                        code="llm_connection_error",
                    )
                    last_error.__cause__ = exc

                if attempt < self.MAX_ATTEMPTS - 1:
                    delay = self.INITIAL_RETRY_DELAY * (2**attempt)
                    await asyncio.sleep(delay)
            else:
                if last_error is not None:
                    raise last_error

                raise LLMError(
                    "Gemini request failed after multiple attempts.",
                    code="llm_http_error",
                )

        candidates = data.get("candidates") or []

        if not candidates:
            raise LLMError(
                "Gemini returned no candidates. The prompt may have been blocked.",
                code="llm_empty_response",
            )

        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []

        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()

        if not text:
            raise LLMError(
                "Gemini returned an empty response.",
                code="llm_empty_response",
            )

        usage = data.get("usageMetadata") or {}

        return LLMResponse(
            content=text,
            model=data.get("modelVersion", self.model),
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
        )
