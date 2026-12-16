"""Configurable embedding provider abstraction (with deterministic test provider and safe unavailable state)."""

from __future__ import annotations

import hashlib
import math
from typing import Protocol

from app.core.config import get_settings


class EmbeddingProvider(Protocol):
    """Protocol for generating fixed-dimension text embeddings."""

    provider_name: str
    model_name: str | None
    is_available: bool

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        """Return normalized float vectors or None if embedding generation is unavailable."""


class DeterministicTestEmbeddingProvider:
    """Deterministic hash-based embedding provider for tests and offline vector indexing.

    Clearly labelled as `deterministic_hash` (never claims neural semantic encoding).
    """

    provider_name = "deterministic_hash"

    def __init__(self, dim: int = 384, model_name: str = "deterministic-hash-v1") -> None:
        self._dim = dim
        self.model_name = model_name
        self.is_available = True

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


class UnavailableEmbeddingProvider:
    """Explicitly reports that no embedding provider is configured (triggers lexical fallback)."""

    provider_name = "unavailable"
    model_name = None
    is_available = False

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        _ = texts
        return None


def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if settings.embedding_provider == "deterministic":
        return DeterministicTestEmbeddingProvider(dim=settings.embedding_dim)
    return UnavailableEmbeddingProvider()
