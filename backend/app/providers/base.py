from abc import ABC, abstractmethod
from collections.abc import Iterator
import math
from typing import Optional


def split_text_for_embedding(
    text: str,
    window_chars: int = 1500,
    overlap_chars: int = 200,
) -> list[str]:
    """
    Split long chunks into overlapping word-safe windows so embedding models with
    smaller token limits (e.g., 512 tokens for bge-small-en-v1.5) encode 100% of
    the page/topic instead of silently truncating the second half.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return [" "]
    if len(cleaned) <= window_chars:
        return [cleaned]

    windows: list[str] = []
    n = len(cleaned)
    start = 0
    step = max(200, window_chars - overlap_chars)

    while start < n:
        end = min(n, start + window_chars)
        if end < n:
            ws = cleaned.rfind(" ", start + int(window_chars * 0.6), end)
            if ws > start:
                end = ws
        segment = cleaned[start:end].strip()
        if segment:
            windows.append(segment)
        if end >= n:
            break
        next_start = max(start + 1, end - overlap_chars)
        if next_start < n and not cleaned[next_start - 1].isspace():
            ws_next = cleaned.find(" ", next_start, end)
            if ws_next != -1 and ws_next < end:
                next_start = ws_next + 1
        start = next_start
        if len(windows) >= 16:
            break
    return windows or [cleaned[:window_chars]]


def mean_pool_vectors(vectors: list[list[float]], weights: Optional[list[float]] = None) -> list[float]:
    """Compute weighted mean of embedding vectors and L2-normalize to unit length."""
    if not vectors:
        return []
    if len(vectors) == 1:
        return vectors[0]

    dims = len(vectors[0])
    w_list = weights if weights and len(weights) == len(vectors) else [1.0] * len(vectors)
    total_w = sum(w_list) or 1.0
    acc = [0.0] * dims
    for vec, w in zip(vectors, w_list):
        for i in range(dims):
            acc[i] += vec[i] * w
    acc = [v / total_w for v in acc]
    norm = math.sqrt(sum(v * v for v in acc))
    if norm > 0:
        acc = [v / norm for v in acc]
    return acc


class EmbeddingProvider(ABC):
    """Pluggable embedding provider interface."""

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """Dimensionality of output vectors."""

    @abstractmethod
    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        """Generate vector embeddings for a batch of document texts."""

    @abstractmethod
    def embed_query(self, query: str) -> list[float]:
        """Generate a vector embedding for a user query."""


class LLMProvider(ABC):
    """Pluggable Large Language Model provider interface."""

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        """
        Generate a grounded response.
        `messages` is a list of dicts: [{"role": "user" | "assistant", "content": "..."}]
        """

    def generate_stream(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> Iterator[str]:
        """Stream text deltas; defaults to yielding the full `generate()` output."""
        full = self.generate(system_prompt=system_prompt, messages=messages, temperature=temperature)
        if full:
            yield full
