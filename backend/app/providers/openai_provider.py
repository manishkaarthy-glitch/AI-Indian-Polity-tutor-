import httpx

from app.providers.base import EmbeddingProvider, LLMProvider


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """Swappable OpenAI-compatible embedding provider."""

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
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        vectors: list[list[float]] = []
        with httpx.Client(timeout=60.0) as client:
            for idx in range(0, len(texts), 50):
                batch = [t[:8000] if t else " " for t in texts[idx : idx + 50]]
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers=headers,
                    json={"model": self._model, "input": batch, "dimensions": self._dimensions},
                )
                resp.raise_for_status()
                data = resp.json()["data"]
                data.sort(key=lambda x: x["index"])
                vectors.extend([item["embedding"] for item in data])
        return vectors

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


class OpenAILLMProvider(LLMProvider):
    """Swappable OpenAI-compatible chat provider."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not configured in backend/.env.")
        self._api_key = api_key
        self._model = model

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        payload_messages = [{"role": "system", "content": system_prompt}, *messages]
        with httpx.Client(timeout=90.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json={
                    "model": self._model,
                    "messages": payload_messages,
                    "temperature": temperature,
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
