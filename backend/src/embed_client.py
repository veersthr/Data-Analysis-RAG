"""Wraps the Hugging Face Inference API for text embeddings.

Design notes (see Section 3 / 12 of the spec):
- Only the live user question needs a fresh embedding call at request time. Schema, glossary,
  and query-example chunks are embedded once during indexing and reused - so we cache
  aggressively, keyed by (model, text) hash, on local disk.
- HF free tier can return 503 while a model cold-starts; retry with exponential backoff.
"""
import hashlib
import json
import time
from pathlib import Path

from huggingface_hub import InferenceClient
from huggingface_hub.errors import HfHubHTTPError

from src.config import settings

CACHE_DIR = Path(__file__).resolve().parent.parent / ".embedding_cache"
MAX_RETRIES = 5
INITIAL_BACKOFF_SECONDS = 2.0


class EmbeddingClient:
    def __init__(self, model: str | None = None, token: str | None = None, cache_dir: Path | None = None):
        self.model = model or settings.EMBEDDING_MODEL
        self._client = InferenceClient(model=self.model, token=token or settings.HF_TOKEN)
        self.cache_dir = cache_dir or CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, text: str) -> Path:
        key = hashlib.sha256(f"{self.model}::{text}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.json"

    def _read_cache(self, text: str) -> list[float] | None:
        path = self._cache_path(text)
        if path.exists():
            return json.loads(path.read_text())
        return None

    def _write_cache(self, text: str, vector: list[float]) -> None:
        self._cache_path(text).write_text(json.dumps(vector))

    def _embed_one_remote(self, text: str) -> list[float]:
        backoff = INITIAL_BACKOFF_SECONDS
        last_error: Exception | None = None

        for attempt in range(MAX_RETRIES):
            try:
                result = self._client.feature_extraction(text)
                vector = result.tolist() if hasattr(result, "tolist") else result
                # Some models return per-token vectors (2D); mean-pool to a single sentence vector.
                if vector and isinstance(vector[0], list):
                    vector = _mean_pool(vector)
                return vector
            except HfHubHTTPError as e:
                status = getattr(e.response, "status_code", None)
                last_error = e
                if status == 503 and attempt < MAX_RETRIES - 1:
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                raise

        raise RuntimeError(f"Embedding failed after {MAX_RETRIES} retries") from last_error

    def embed(self, text: str, use_cache: bool = True) -> list[float]:
        """Embed a single string, using the local cache unless use_cache=False."""
        if use_cache:
            cached = self._read_cache(text)
            if cached is not None:
                return cached

        vector = self._embed_one_remote(text)

        if use_cache:
            self._write_cache(text, vector)

        return vector

    def embed_batch(self, texts: list[str], use_cache: bool = True) -> list[list[float]]:
        return [self.embed(t, use_cache=use_cache) for t in texts]


def _mean_pool(token_vectors: list[list[float]]) -> list[float]:
    dim = len(token_vectors[0])
    sums = [0.0] * dim
    for vec in token_vectors:
        for i, v in enumerate(vec):
            sums[i] += v
    n = len(token_vectors)
    return [s / n for s in sums]
