import os

from app.core.logging import get_logger
from app.providers.base import EmbeddingProvider, mean_pool_vectors, split_text_for_embedding

logger = get_logger(__name__)

_cached_models: dict[str, object] = {}


class LocalFastEmbedProvider(EmbeddingProvider):
    """
    Zero-cost, zero-rate-limit compact ONNX embedding provider using FastEmbed.
    Default model `BAAI/bge-small-en-v1.5` (~67 MB) has a 512-token window; long
    page/topic chunks are embedded via overlapping 1,500-char windows and
    length-weighted mean-pooled so 100% of the chunk is searchable semantically.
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
        # Expand any long complete-page chunk into overlapping 1,500-char sub-windows
        # so the 512-token ONNX model never drops the second half of a page or topic.
        flat_windows: list[str] = []
        slices: list[tuple[int, int, list[float]]] = []
        for t in texts:
            wins = split_text_for_embedding(t, window_chars=1500, overlap_chars=200)
            start = len(flat_windows)
            flat_windows.extend(wins)
            slices.append((start, len(flat_windows), [float(len(w)) for w in wins]))

        flat_vectors: list[list[float]] = []
        for idx, vec in enumerate(model.embed(flat_windows, batch_size=32)):
            flat_vectors.append(self._fit_dims(vec))
            if (idx + 1) % 500 == 0 or (idx + 1) == len(flat_windows):
                logger.info("Embedded %d/%d windows locally", idx + 1, len(flat_windows))

        vectors: list[list[float]] = []
        for start, end, weights in slices:
            pooled = mean_pool_vectors(flat_vectors[start:end], weights=weights)
            vectors.append(pooled)
        return vectors

    def embed_query(self, query: str) -> list[float]:
        model = self._get_model()
        prefixed = f"Represent this sentence for searching relevant passages: {query[:2000]}"
        vec = next(model.embed([prefixed]))
        return self._fit_dims(vec)
