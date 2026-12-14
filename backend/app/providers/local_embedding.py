import os

from app.core.logging import get_logger
from app.providers.base import EmbeddingProvider

logger = get_logger(__name__)

_cached_models: dict[str, object] = {}


class LocalFastEmbedProvider(EmbeddingProvider):
    """
    Zero-cost, zero-rate-limit compact ONNX embedding provider using FastEmbed.
    Default model `BAAI/bge-small-en-v1.5` (~67 MB) fits cleanly inside serverless
    `/tmp` budgets and is zero-padded to match `dimensions` (768) while preserving
    exact cosine similarity.
    """

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", dimensions: int = 768):
        self._model_name = model_name
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _fit_dims(self, vec) -> list[float]:
        values = [float(x) for x in vec]
        if len(values) < self._dimensions:
            values.extend([0.0] * (self._dimensions - len(values)))
        elif len(values) > self._dimensions:
            values = values[: self._dimensions]
        return values

    def _get_model(self):
        if self._model_name not in _cached_models:
            cache_dir = None
            if os.environ.get("VERCEL"):
                os.environ["HF_HUB_DISABLE_XET"] = "1"
                os.environ["HF_HOME"] = "/tmp/fastembed_cache"
                os.environ["HUGGINGFACE_HUB_CACHE"] = "/tmp/fastembed_cache"
                os.environ["XDG_CACHE_HOME"] = "/tmp/fastembed_cache"
                os.environ["FASTEMBED_CACHE_PATH"] = "/tmp/fastembed_cache"
                cache_dir = "/tmp/fastembed_cache"
                os.makedirs(cache_dir, exist_ok=True)

            from fastembed import TextEmbedding

            logger.info("Loading local FastEmbed model: %s (cache_dir=%s)", self._model_name, cache_dir)
            kwargs = {"cache_dir": cache_dir} if cache_dir else {}
            _cached_models[self._model_name] = TextEmbedding(model_name=self._model_name, **kwargs)
        return _cached_models[self._model_name]

    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        safe_texts = [t[:6000] if t else " " for t in texts]
        vectors: list[list[float]] = []
        for idx, vec in enumerate(model.embed(safe_texts, batch_size=32)):
            vectors.append(self._fit_dims(vec))
            if (idx + 1) % 500 == 0 or (idx + 1) == len(safe_texts):
                logger.info("Embedded %d/%d chunks locally", idx + 1, len(safe_texts))
        return vectors

    def embed_query(self, query: str) -> list[float]:
        model = self._get_model()
        prefixed = f"Represent this sentence for searching relevant passages: {query[:2000]}"
        vec = next(model.embed([prefixed]))
        return self._fit_dims(vec)
