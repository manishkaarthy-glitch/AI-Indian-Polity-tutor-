from collections.abc import Iterator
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

# Process-local 60s circuit-breaker for models returning 503/429 so we skip overloaded
# endpoints immediately instead of waiting on repeated busy timeouts.
_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}
_COOLDOWN_SECONDS = 60.0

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
    """Google Gemini text generation provider with minimal-thinking speed, streaming, and MAX_TOKENS auto-continuation."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.1-flash-lite",
        max_output_tokens: int = 32768,
        auto_continue: bool = True,
        max_continuations: int = 5,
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

    def _candidate_models(self) -> list[str]:
        ordered = list(
            dict.fromkeys(
                [
                    self._model,
                    "gemini-3.1-flash-lite",
                    "gemini-3.5-flash-lite",
                    "gemini-3.5-flash",
                    "gemini-3.6-flash",
                ]
            )
        )
        now = time.monotonic()
        healthy = [m for m in ordered if _MODEL_COOLDOWN_UNTIL.get(m, 0.0) <= now]
        cooling = [m for m in ordered if _MODEL_COOLDOWN_UNTIL.get(m, 0.0) > now]
        # Try healthy models first, keeping cooling models as last resort
        return healthy + cooling

    def _build_config(
        self,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        use_minimal_thinking: bool = True,
    ) -> types.GenerateContentConfig:
        kwargs: dict = {
            "system_instruction": system_prompt,
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        if use_minimal_thinking:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="MINIMAL")
        return types.GenerateContentConfig(**kwargs)

    def _to_contents(self, messages: list[dict[str, str]]) -> list[types.Content]:
        contents: list[types.Content] = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg["content"])],
                )
            )
        return contents

    def _call_model_once(
        self,
        model_name: str,
        system_prompt: str,
        contents: list[types.Content],
        temperature: float,
        max_tokens: int,
    ):
        token_ladder = list(dict.fromkeys([max_tokens, min(max_tokens, 16384), min(max_tokens, 8192)]))
        use_minimal_thinking = True
        last_exc: Optional[Exception] = None
        for idx, limit in enumerate(token_ladder):
            for _think_try in range(2):
                try:
                    return self._client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=self._build_config(
                            system_prompt=system_prompt,
                            temperature=temperature,
                            max_tokens=limit,
                            use_minimal_thinking=use_minimal_thinking,
                        ),
                    )
                except Exception as exc:
                    last_exc = exc
                    err_low = str(exc).lower()
                    if use_minimal_thinking and ("thinking" in err_low and "400" in err_low):
                        use_minimal_thinking = False
                        continue
                    has_lower = idx + 1 < len(token_ladder)
                    if has_lower and ("max_output_tokens" in err_low or "400" in err_low):
                        logger.warning(
                            "Model %s rejected max_output_tokens=%d; stepping down to %d",
                            model_name,
                            limit,
                            token_ladder[idx + 1],
                        )
                        break
                    raise
        raise last_exc  # pragma: no cover

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        base_contents = self._to_contents(messages)
        last_error: Optional[Exception] = None
        for model_name in self._candidate_models():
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
                if any(code in err_str for code in ("503", "429", "UNAVAILABLE", "404", "NOT_FOUND")):
                    _MODEL_COOLDOWN_UNTIL[model_name] = time.monotonic() + _COOLDOWN_SECONDS
                    logger.warning(
                        "Gemini model %s unavailable/busy, cooling down %ds and failing over fast: %s",
                        model_name,
                        int(_COOLDOWN_SECONDS),
                        exc,
                    )
                    continue
                raise
        raise RuntimeError(f"All Gemini chat models are temporarily unavailable: {last_error}")

    def generate_stream(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> Iterator[str]:
        """Stream text deltas live from Gemini with fast model failover and MAX_TOKENS auto-continuation."""
        base_contents = self._to_contents(messages)
        last_error: Optional[Exception] = None

        for model_name in self._candidate_models():
            use_minimal_thinking = True
            emitted_any = False
            try:
                contents = list(base_contents)
                for turn in range(1 + (self._max_continuations if self._auto_continue else 0)):
                    turn_parts: list[str] = []
                    hit_max_tokens = False

                    for _think_try in range(2):
                        try:
                            stream = self._client.models.generate_content_stream(
                                model=model_name,
                                contents=contents,
                                config=self._build_config(
                                    system_prompt=system_prompt,
                                    temperature=temperature,
                                    max_tokens=self._max_output_tokens,
                                    use_minimal_thinking=use_minimal_thinking,
                                ),
                            )
                            for chunk in stream:
                                delta = getattr(chunk, "text", None) or ""
                                if delta:
                                    emitted_any = True
                                    turn_parts.append(delta)
                                    yield delta
                                if _is_max_tokens_finish(chunk):
                                    hit_max_tokens = True
                            break
                        except Exception as exc:
                            err_low = str(exc).lower()
                            if not emitted_any and use_minimal_thinking and ("thinking" in err_low and "400" in err_low):
                                use_minimal_thinking = False
                                continue
                            raise

                    turn_text = "".join(turn_parts).strip()
                    if not hit_max_tokens or not turn_text or not self._auto_continue:
                        return

                    if turn < self._max_continuations:
                        logger.info(
                            "Streaming Gemini model %s hit MAX_TOKENS; continuing %d/%d",
                            model_name,
                            turn + 1,
                            self._max_continuations,
                        )
                        yield "\n\n"
                        contents.append(
                            types.Content(
                                role="model",
                                parts=[types.Part.from_text(text=turn_text)],
                            )
                        )
                        contents.append(
                            types.Content(
                                role="user",
                                parts=[types.Part.from_text(text=CONTINUATION_PROMPT)],
                            )
                        )
                return
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                if not emitted_any and any(
                    code in err_str for code in ("503", "429", "UNAVAILABLE", "404", "NOT_FOUND")
                ):
                    _MODEL_COOLDOWN_UNTIL[model_name] = time.monotonic() + _COOLDOWN_SECONDS
                    logger.warning(
                        "Streaming Gemini model %s unavailable/busy, cooling down %ds and failing over fast: %s",
                        model_name,
                        int(_COOLDOWN_SECONDS),
                        exc,
                    )
                    continue
                raise
        raise RuntimeError(f"All Gemini chat models are temporarily unavailable: {last_error}")
