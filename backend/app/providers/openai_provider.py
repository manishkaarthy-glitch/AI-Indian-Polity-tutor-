import httpx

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


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """Swappable OpenAI-compatible embedding provider with windowed mean-pooling."""

    def __init__(self, api_key: str, model: str = "text-embedding-3-small", dimensions: int = 768):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not configured in backend/.env.")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        if not texts:
            return []
        flat_windows: list[str] = []
        slices: list[tuple[int, int, list[float]]] = []
        for t in texts:
            wins = split_text_for_embedding(t, window_chars=24000, overlap_chars=600)
            start = len(flat_windows)
            flat_windows.extend(wins)
            slices.append((start, len(flat_windows), [float(len(w)) for w in wins]))

        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        flat_vectors: list[list[float]] = []
        with httpx.Client(timeout=60.0) as client:
            for idx in range(0, len(flat_windows), 50):
                batch = flat_windows[idx : idx + 50]
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers=headers,
                    json={"model": self._model, "input": batch, "dimensions": self._dimensions},
                )
                resp.raise_for_status()
                data = resp.json()["data"]
                data.sort(key=lambda x: x["index"])
                flat_vectors.extend([item["embedding"] for item in data])

        return [
            mean_pool_vectors(flat_vectors[start:end], weights=weights)
            for start, end, weights in slices
        ]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


class OpenAILLMProvider(LLMProvider):
    """Swappable OpenAI-compatible chat provider with high token budgets and length auto-continuation."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        max_output_tokens: int = 16384,
        auto_continue: bool = True,
        max_continuations: int = 2,
    ):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not configured in backend/.env.")
        self._api_key = api_key
        self._model = model
        self._max_output_tokens = max(4096, int(max_output_tokens))
        self._auto_continue = auto_continue
        self._max_continuations = max(0, int(max_continuations))

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        payload_messages = [{"role": "system", "content": system_prompt}, *messages]
        collected: list[str] = []

        with httpx.Client(timeout=120.0) as client:
            for turn in range(1 + (self._max_continuations if self._auto_continue else 0)):
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers=headers,
                    json={
                        "model": self._model,
                        "messages": payload_messages,
                        "temperature": temperature,
                        "max_tokens": self._max_output_tokens,
                    },
                )
                resp.raise_for_status()
                choice = resp.json()["choices"][0]
                piece = (choice["message"]["content"] or "").strip()
                if not piece:
                    break
                collected.append(piece)

                if choice.get("finish_reason") != "length" or not self._auto_continue:
                    break

                logger.info(
                    "OpenAI model %s hit max_tokens; running auto-continuation %d/%d",
                    self._model,
                    turn + 1,
                    self._max_continuations,
                )
                payload_messages.append({"role": "assistant", "content": piece})
                payload_messages.append({"role": "user", "content": CONTINUATION_PROMPT})

        return "\n\n".join(collected).strip()
