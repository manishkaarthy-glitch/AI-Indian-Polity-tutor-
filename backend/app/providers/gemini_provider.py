import time
from typing import Optional

from google import genai
from google.genai import types

from app.core.logging import get_logger
from app.providers.base import EmbeddingProvider, LLMProvider

logger = get_logger(__name__)


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Google Gemini embedding provider with batching and rate-limit retry."""

    def __init__(self, api_key: str, model: str = "gemini-embedding-001", dimensions: int = 768):
        if not api_key or api_key == "YOUR_GEMINI_API_KEY":
            raise ValueError(
                "GEMINI_API_KEY is not configured. Please add your Gemini API key in backend/.env."
            )
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _embed_batch(self, batch: list[str], task_type: str) -> list[list[float]]:
        last_error: Optional[Exception] = None
        for attempt in range(4):
            try:
                response = self._client.models.embed_content(
                    model=self._model,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=self._dimensions,
                    ),
                )
                return [list(emb.values) for emb in response.embeddings]
            except Exception as exc:
                last_error = exc
                wait_seconds = 1.5 * (2**attempt)
                logger.warning(
                    "Gemini embedding batch failed (attempt %d/4): %s — retrying in %.1fs",
                    attempt + 1,
                    exc,
                    wait_seconds,
                )
                time.sleep(wait_seconds)
        raise RuntimeError(f"Gemini embedding request failed after retries: {last_error}")

    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        if not texts:
            return []
        batch_size = 50
        vectors: list[list[float]] = []
        for idx in range(0, len(texts), batch_size):
            batch = [t[:8000] if t else " " for t in texts[idx : idx + batch_size]]
            vectors.extend(self._embed_batch(batch, task_type=task_type))
        return vectors

    def embed_query(self, query: str) -> list[float]:
        result = self._embed_batch([query[:4000] if query else " "], task_type="RETRIEVAL_QUERY")
        return result[0]


class GeminiLLMProvider(LLMProvider):
    """Google Gemini text generation provider."""

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite"):
        if not api_key or api_key == "YOUR_GEMINI_API_KEY":
            raise ValueError(
                "GEMINI_API_KEY is not configured. Please add your Gemini API key in backend/.env."
            )
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        contents: list[types.Content] = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg["content"])],
                )
            )

        candidate_models = list(
            dict.fromkeys([self._model, "gemini-3.5-flash", "gemini-3.1-flash-lite"])
        )
        last_error: Optional[Exception] = None
        for model_name in candidate_models:
            for attempt in range(2):
                try:
                    response = self._client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=temperature,
                            max_output_tokens=4096,
                        ),
                    )
                    return (response.text or "").strip()
                except Exception as exc:
                    last_error = exc
                    err_str = str(exc)
                    if "503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str:
                        logger.warning(
                            "Gemini model %s busy (attempt %d/2): %s",
                            model_name,
                            attempt + 1,
                            exc,
                        )
                        time.sleep(1.0 * (attempt + 1))
                        continue
                    if "404" in err_str or "NOT_FOUND" in err_str:
                        logger.warning("Gemini model %s unavailable, trying fallback", model_name)
                        break
                    raise
        raise RuntimeError(f"All Gemini chat models are temporarily unavailable: {last_error}")
