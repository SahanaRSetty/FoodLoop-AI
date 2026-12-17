"""Configurable neural, deterministic-test, and lexical-fallback embedding providers."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import threading
from collections import OrderedDict
from typing import Any, Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_MODEL_CACHE_LOCK = threading.Lock()
_LOADED_MODELS: dict[tuple[str, str | None], Any] = {}
_QUERY_CACHE_LOCK = threading.Lock()
_QUERY_CACHE: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_QUERY_CACHE_MAX = 256
_INFERENCE_SEMAPHORE: asyncio.Semaphore | None = None


def _get_semaphore(max_concurrency: int) -> asyncio.Semaphore:
    global _INFERENCE_SEMAPHORE
    if _INFERENCE_SEMAPHORE is None:
        _INFERENCE_SEMAPHORE = asyncio.Semaphore(max_concurrency)
    return _INFERENCE_SEMAPHORE


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0.0:
        return vec
    return [float(v / norm) for v in vec]


def _validate_vectors(vectors: list[list[float]], expected_dim: int) -> list[list[float]]:
    validated: list[list[float]] = []
    for vec in vectors:
        if len(vec) != expected_dim:
            raise ValueError(f"Embedding dimension mismatch: expected {expected_dim}, got {len(vec)}")
        validated.append(_l2_normalize(vec))
    return validated


class EmbeddingProvider(Protocol):
    """Protocol for generating fixed-dimension text embeddings."""

    provider_name: str
    model_name: str | None
    dimension: int
    is_available: bool
    status_message: str

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        """Return normalized float vectors or None if embedding generation is unavailable."""

    async def embed_query(self, query: str) -> list[float] | None:
        """Return normalized float vector for a single search query."""

    async def embed_documents(self, texts: list[str]) -> list[list[float]] | None:
        """Return normalized float vectors for document chunks."""


class NeuralEmbeddingProvider:
    """Local CPU neural sentence embedding provider backed by `fastembed` (ONNX Runtime)."""

    provider_name = "neural_onnx"

    def __init__(
        self,
        *,
        model_name: str,
        dim: int = 384,
        cache_dir: str | None = None,
        batch_size: int = 32,
        max_concurrency: int = 2,
    ) -> None:
        self.model_name = model_name
        self.dimension = dim
        self._cache_dir = cache_dir or None
        self._batch_size = batch_size
        self._max_concurrency = max_concurrency
        self._load_error: str | None = None
        self._model = self._get_or_load_model()

    def _get_or_load_model(self) -> Any | None:
        cache_key = (self.model_name, self._cache_dir)
        with _MODEL_CACHE_LOCK:
            cached = _LOADED_MODELS.get(cache_key)
            if cached is not None:
                return cached
            try:
                from fastembed import TextEmbedding

                model = TextEmbedding(model_name=self.model_name, cache_dir=self._cache_dir)
                _LOADED_MODELS[cache_key] = model
                return model
            except Exception as exc:
                self._load_error = f"{type(exc).__name__}: {exc}"
                logger.warning("Failed to load neural embedding model '%s': %s", self.model_name, type(exc).__name__)
                return None

    @property
    def is_available(self) -> bool:
        return self._model is not None

    @property
    def status_message(self) -> str:
        if self._model is not None:
            return f"Loaded neural ONNX model '{self.model_name}' ({self.dimension}-dim)"
        return f"Neural model unavailable ({self._load_error or 'load failed'}); lexical fallback active"

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        assert self._model is not None
        raw = [list(map(float, vec)) for vec in self._model.embed(texts, batch_size=self._batch_size)]
        return _validate_vectors(raw, self.dimension)

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        if not texts:
            return []
        cleaned = [t.strip() for t in texts]
        if any(not t for t in cleaned):
            raise ValueError("Cannot embed empty text")
        if self._model is None:
            return None

        sem = _get_semaphore(self._max_concurrency)
        try:
            async with sem:
                return await asyncio.to_thread(self._embed_sync, cleaned)
        except Exception as exc:
            logger.warning("Neural embedding inference failed: %s", type(exc).__name__)
            return None

    async def embed_query(self, query: str) -> list[float] | None:
        cleaned = query.strip()
        if not cleaned or self._model is None:
            return None
        cache_key = (self.model_name, cleaned)
        with _QUERY_CACHE_LOCK:
            hit = _QUERY_CACHE.get(cache_key)
            if hit is not None:
                _QUERY_CACHE.move_to_end(cache_key)
                return hit
        vecs = await self.embed_texts([cleaned])
        if not vecs:
            return None
        with _QUERY_CACHE_LOCK:
            _QUERY_CACHE[cache_key] = vecs[0]
            if len(_QUERY_CACHE) > _QUERY_CACHE_MAX:
                _QUERY_CACHE.popitem(last=False)
        return vecs[0]

    async def embed_documents(self, texts: list[str]) -> list[list[float]] | None:
        return await self.embed_texts(texts)


class DeterministicTestEmbeddingProvider:
    """Deterministic hash-based embedding provider for tests and offline vector indexing.

    Clearly labelled as `deterministic_hash` (never claims neural semantic encoding).
    """

    provider_name = "deterministic_hash"

    def __init__(self, dim: int = 384, model_name: str = "deterministic-hash-v1") -> None:
        self._dim = dim
        self.dimension = dim
        self.model_name = model_name
        self.is_available = True
        self.status_message = f"Deterministic hash provider ({dim}-dim, test/offline only)"

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = [t.strip(".,;:!?()[]{}\"'").lower() for t in text.split() if t.strip()]
        if not tokens:
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dim
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 6) for v in vec]

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        return [self._embed_one(t) for t in texts]

    async def embed_query(self, query: str) -> list[float] | None:
        return self._embed_one(query)

    async def embed_documents(self, texts: list[str]) -> list[list[float]] | None:
        return await self.embed_texts(texts)


class LexicalFallbackEmbeddingProvider:
    """Explicit lexical-only mode (no vector embeddings generated)."""

    provider_name = "lexical_fallback"
    model_name = None
    dimension = 0
    is_available = False
    status_message = "Lexical fallback mode selected; vector embeddings disabled"

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        _ = texts
        return None

    async def embed_query(self, query: str) -> list[float] | None:
        _ = query
        return None

    async def embed_documents(self, texts: list[str]) -> list[list[float]] | None:
        _ = texts
        return None


class UnavailableEmbeddingProvider:
    """Explicitly reports that no embedding provider is configured (triggers lexical fallback)."""

    provider_name = "unavailable"
    model_name = None
    dimension = 0
    is_available = False
    status_message = "Embedding provider unavailable; lexical fallback active"

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        _ = texts
        return None

    async def embed_query(self, query: str) -> list[float] | None:
        _ = query
        return None

    async def embed_documents(self, texts: list[str]) -> list[list[float]] | None:
        _ = texts
        return None


_NEURAL_SINGLETON: NeuralEmbeddingProvider | None = None
_NEURAL_SINGLETON_KEY: tuple[str, int, str] | None = None


def get_embedding_provider() -> EmbeddingProvider:
    global _NEURAL_SINGLETON, _NEURAL_SINGLETON_KEY
    settings = get_settings()
    if settings.embedding_provider == "neural":
        key = (settings.embedding_model, settings.embedding_dim, settings.embedding_cache_dir)
        if _NEURAL_SINGLETON is None or _NEURAL_SINGLETON_KEY != key:
            _NEURAL_SINGLETON = NeuralEmbeddingProvider(
                model_name=settings.embedding_model,
                dim=settings.embedding_dim,
                cache_dir=settings.embedding_cache_dir or None,
                batch_size=settings.embedding_batch_size,
                max_concurrency=settings.embedding_max_concurrency,
            )
            _NEURAL_SINGLETON_KEY = key
        return _NEURAL_SINGLETON
    if settings.embedding_provider == "deterministic":
        return DeterministicTestEmbeddingProvider(dim=settings.embedding_dim)
    if settings.embedding_provider == "lexical_fallback":
        return LexicalFallbackEmbeddingProvider()
    return UnavailableEmbeddingProvider()


def get_embedding_provider_status() -> dict[str, Any]:
    provider = get_embedding_provider()
    return {
        "provider": provider.provider_name,
        "model": provider.model_name,
        "dimension": provider.dimension,
        "available": provider.is_available,
        "status_message": provider.status_message,
    }
