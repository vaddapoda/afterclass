from app.core.config import Settings
from app.services.llm.base import LLMError
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.ollama_provider import OllamaProvider


def build_llm_provider(settings: Settings) -> OllamaProvider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout=settings.ollama_timeout,
        )

    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key or not settings.gemini_api_key.strip():
            raise LLMError(
                "Gemini API key is not configured.",
                code="llm_missing_api_key",
            )
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout=settings.gemini_timeout,
        )

    raise LLMError(
        f"Unsupported LLM provider: {settings.llm_provider}",
        code="unsupported_llm_provider",
    )
