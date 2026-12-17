import time
from typing import Optional

from google import genai
from google.genai import types

from app.core.logging import get_logger
from app.providers.base import (
    EmbeddingProvider,
    LLMProvider,
    mean_pool_vectors,
    split_text_for_embedding,
)

logger = get_logger(__name__)

CONTINUATION_PROMPT = (
    "Continue seamlessly from the exact point where your previous answer stopped. "
    "Do NOT repeat any already written text. Finish all remaining points from the "
    "retrieved <source_chunk> context and close with the complete Source References section."
)


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Google Gemini embedding provider with batching, windowed pooling, and rate-limit retry."""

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
        # gemini-embedding-001 supports 2,048 tokens (~7,000 chars); window-pool longer texts
        flat_windows: list[str] = []
        slices: list[tuple[int, int, list[float]]] = []
        for t in texts:
            wins = split_text_for_embedding(t, window_chars=7000, overlap_chars=400)
            start = len(flat_windows)
            flat_windows.extend(wins)
            slices.append((start, len(flat_windows), [float(len(w)) for w in wins]))

        batch_size = 50
        flat_vectors: list[list[float]] = []
        for idx in range(0, len(flat_windows), batch_size):
            batch = flat_windows[idx : idx + batch_size]
            flat_vectors.extend(self._embed_batch(batch, task_type=task_type))

        return [
            mean_pool_vectors(flat_vectors[start:end], weights=weights)
            for start, end, weights in slices
        ]

    def embed_query(self, query: str) -> list[float]:
        result = self._embed_batch([query[:6000] if query else " "], task_type="RETRIEVAL_QUERY")
        return result[0]


def _is_max_tokens_finish(response) -> bool:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return False
    reason = getattr(candidates[0], "finish_reason", None)
    if reason is None:
        return False
    return "MAX_TOKENS" in str(reason).upper()


class GeminiLLMProvider(LLMProvider):
    """Google Gemini text generation provider with high token budgets and MAX_TOKENS auto-continuation."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        max_output_tokens: int = 16384,
        auto_continue: bool = True,
        max_continuations: int = 2,
    ):
        if not api_key or api_key == "YOUR_GEMINI_API_KEY":
            raise ValueError(
                "GEMINI_API_KEY is not configured. Please add your Gemini API key in backend/.env."
            )
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._max_output_tokens = max(4096, int(max_output_tokens))
        self._auto_continue = auto_continue
        self._max_continuations = max(0, int(max_continuations))

    def _call_model_once(
        self,
        model_name: str,
        system_prompt: str,
        contents: list[types.Content],
        temperature: float,
        max_tokens: int,
    ):
        token_ladder = list(dict.fromkeys([max_tokens, min(max_tokens, 16384), min(max_tokens, 8192)]))
        last_exc: Optional[Exception] = None
        for idx, limit in enumerate(token_ladder):
            try:
                return self._client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=temperature,
                        max_output_tokens=limit,
                    ),
                )
            except Exception as exc:
                last_exc = exc
                err_str = str(exc)
                has_lower = idx + 1 < len(token_ladder)
                if has_lower and ("max_output_tokens" in err_str.lower() or "400" in err_str):
                    logger.warning(
                        "Model %s rejected max_output_tokens=%d; stepping down to %d",
                        model_name,
                        limit,
                        token_ladder[idx + 1],
                    )
                    continue
                raise
        raise last_exc  # pragma: no cover

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        base_contents: list[types.Content] = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            base_contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg["content"])],
                )
            )

        candidate_models = list(
            dict.fromkeys(
                [self._model, "gemini-3.5-flash", "gemini-2.5-flash", "gemini-3.1-flash-lite"]
            )
        )
        last_error: Optional[Exception] = None
        for model_name in candidate_models:
            for attempt in range(2):
                try:
                    contents = list(base_contents)
                    response = self._call_model_once(
                        model_name=model_name,
                        system_prompt=system_prompt,
                        contents=contents,
                        temperature=temperature,
                        max_tokens=self._max_output_tokens,
                    )
                    collected: list[str] = [(response.text or "").strip()]

                    # Automatically continue if the model hit MAX_TOKENS so answers NEVER cut off halfway
                    continuations = 0
                    while (
                        self._auto_continue
                        and continuations < self._max_continuations
                        and collected[-1]
                        and _is_max_tokens_finish(response)
                    ):
                        continuations += 1
                        logger.info(
                            "Gemini model %s hit MAX_TOKENS; running auto-continuation %d/%d",
                            model_name,
                            continuations,
                            self._max_continuations,
                        )
                        contents.append(
                            types.Content(
                                role="model",
                                parts=[types.Part.from_text(text=collected[-1])],
                            )
                        )
                        contents.append(
                            types.Content(
                                role="user",
                                parts=[types.Part.from_text(text=CONTINUATION_PROMPT)],
                            )
                        )
                        response = self._call_model_once(
                            model_name=model_name,
                            system_prompt=system_prompt,
                            contents=contents,
                            temperature=temperature,
                            max_tokens=self._max_output_tokens,
                        )
                        next_piece = (response.text or "").strip()
                        if not next_piece:
                            break
                        collected.append(next_piece)

                    return "\n\n".join(part for part in collected if part).strip()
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
