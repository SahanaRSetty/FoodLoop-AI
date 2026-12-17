"""Unit tests for Phase 19 neural embedding provider and abstractions."""

from __future__ import annotations

import math

import pytest

from app.rag.embeddings.provider import (
    DeterministicTestEmbeddingProvider,
    LexicalFallbackEmbeddingProvider,
    NeuralEmbeddingProvider,
    UnavailableEmbeddingProvider,
    get_embedding_provider,
)


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


@pytest.mark.asyncio
async def test_deterministic_provider_returns_normalized_384_vectors() -> None:
    provider = DeterministicTestEmbeddingProvider()
    assert provider.is_available is True
    assert provider.dimension == 384

    vecs = await provider.embed_documents(["chilled food storage", "baked bread surplus"])
    assert vecs is not None
    assert len(vecs) == 2
    for v in vecs:
        assert len(v) == 384
        assert math.isclose(math.sqrt(sum(x * x for x in v)), 1.0, rel_tol=1e-4)


@pytest.mark.asyncio
async def test_unavailable_and_lexical_providers_report_unavailable() -> None:
    for provider in (UnavailableEmbeddingProvider(), LexicalFallbackEmbeddingProvider()):
        assert provider.is_available is False
        assert await provider.embed_query("any query") is None
        assert await provider.embed_documents(["doc"]) is None


@pytest.mark.asyncio
async def test_neural_embedding_provider_semantic_similarity_and_caching() -> None:
    provider = NeuralEmbeddingProvider(model_name="sentence-transformers/all-MiniLM-L6-v2")
    assert provider.is_available is True
    assert provider.dimension == 384
    assert provider.model_name == "sentence-transformers/all-MiniLM-L6-v2"

    q_vec = await provider.embed_query("cold chain refrigeration for milk and dairy")
    doc_vecs = await provider.embed_documents(
        [
            "Chilled perishable dairy products must remain under continuous refrigeration.",
            "Aerospace orbital rocket propulsion fuel injection system.",
        ]
    )
    assert q_vec is not None
    assert doc_vecs is not None
    assert len(q_vec) == 384
    assert math.isclose(math.sqrt(sum(x * x for x in q_vec)), 1.0, rel_tol=1e-4)

    sim_related = _cosine(q_vec, doc_vecs[0])
    sim_unrelated = _cosine(q_vec, doc_vecs[1])
    assert sim_related > sim_unrelated
    assert sim_related > 0.35

    # Cached query returns identical vector
    q_vec_cached = await provider.embed_query("cold chain refrigeration for milk and dairy")
    assert q_vec_cached == q_vec


def test_get_embedding_provider_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("EMBEDDING_PROVIDER", "unavailable")
    get_settings.cache_clear()
    try:
        assert isinstance(get_embedding_provider(), UnavailableEmbeddingProvider)
    finally:
        monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
        get_settings.cache_clear()

    assert isinstance(get_embedding_provider(), NeuralEmbeddingProvider)
