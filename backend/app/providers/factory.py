from typing import Optional

from app.core.config import get_settings
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.gemini_provider import GeminiEmbeddingProvider, GeminiLLMProvider
from app.providers.local_embedding import LocalFastEmbedProvider
from app.providers.openai_provider import OpenAIEmbeddingProvider, OpenAILLMProvider

_embedding_override: Optional[EmbeddingProvider] = None
_llm_override: Optional[LLMProvider] = None


def set_provider_overrides(
    embedding_provider: Optional[EmbeddingProvider] = None,
    llm_provider: Optional[LLMProvider] = None,
) -> None:
    """Allow dependency overrides for testing or runtime swapping."""
    global _embedding_override, _llm_override
    _embedding_override = embedding_provider
    _llm_override = llm_provider


def clear_provider_overrides() -> None:
    global _embedding_override, _llm_override
    _embedding_override = None
    _llm_override = None


def get_embedding_provider() -> EmbeddingProvider:
    if _embedding_override is not None:
        return _embedding_override
    settings = get_settings()
    provider = settings.embedding_provider.lower()
    if provider == "gemini":
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    if provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    if provider == "local":
        return LocalFastEmbedProvider(
            model_name=settings.local_embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    raise ValueError(f"Unsupported EMBEDDING_PROVIDER: {settings.embedding_provider}")


def get_llm_provider() -> LLMProvider:
    if _llm_override is not None:
        return _llm_override
    settings = get_settings()
    provider = settings.llm_provider.lower()
    if provider == "gemini":
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_chat_model,
            max_output_tokens=settings.llm_max_output_tokens,
            auto_continue=settings.llm_auto_continue,
            max_continuations=settings.llm_max_continuations,
        )
    if provider == "openai":
        return OpenAILLMProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_chat_model,
            max_output_tokens=settings.llm_max_output_tokens,
            auto_continue=settings.llm_auto_continue,
            max_continuations=settings.llm_max_continuations,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
