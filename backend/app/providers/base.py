from abc import ABC, abstractmethod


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
