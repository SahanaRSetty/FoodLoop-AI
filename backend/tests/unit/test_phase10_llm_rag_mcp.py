"""Unit tests for Phase 10 LLM gateway, RAG chunking/embeddings, and MCP registry."""

from __future__ import annotations

import uuid

import anthropic
import httpx
import pytest
from pydantic import BaseModel

from app.agents.shared.llm import LLMGateway, get_llm_runtime_status
from app.core.errors import BadRequestError, NotFoundError
from app.mcp.tools import mcp_tool_registry
from app.rag.embeddings.provider import (
    DeterministicTestEmbeddingProvider,
    UnavailableEmbeddingProvider,
)
from app.rag.ingestion.pipeline import chunk_text, clean_text


class _SampleSchema(BaseModel):
    summary: str


async def test_llm_gateway_deterministic_and_missing_key() -> None:
    gw = LLMGateway()
    res_det = await gw.generate_structured(
        system_prompt="s",
        user_prompt="u",
        response_model=_SampleSchema,
        requested_mode="deterministic",
    )
    assert res_det.used_llm is False
    assert res_det.provider == "deterministic"

    res_missing = await gw.generate_structured(
        system_prompt="s",
        user_prompt="u",
        response_model=_SampleSchema,
        requested_mode="llm_assisted",
    )
    assert res_missing.used_llm is False
    assert res_missing.parsed_output is None


async def test_llm_gateway_timeout_error_and_malformed_fallback() -> None:
    class _TimeoutProvider:
        provider_name = "mock"

        async def complete_json(self, **kwargs):
            req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
            raise anthropic.APITimeoutError(request=req)

    class _BadJsonProvider:
        provider_name = "mock"

        async def complete_json(self, **kwargs):
            return "{not valid json"

    class _WrongSchemaProvider:
        provider_name = "mock"

        async def complete_json(self, **kwargs):
            return '{"wrong_field": 123}'

    class _ValidProvider:
        provider_name = "mock"

        async def complete_json(self, **kwargs):
            return '{"summary": "Valid output"}'

    for bad_provider in (_TimeoutProvider(), _BadJsonProvider(), _WrongSchemaProvider()):
        res = await LLMGateway(provider=bad_provider).generate_structured(
            system_prompt="s",
            user_prompt="u",
            response_model=_SampleSchema,
            requested_mode="llm_assisted",
        )
        assert res.used_llm is False
        assert res.parsed_output is None
        assert res.fallback_reason is not None

    ok_res = await LLMGateway(provider=_ValidProvider()).generate_structured(
        system_prompt="s",
        user_prompt="u",
        response_model=_SampleSchema,
        requested_mode="llm_assisted",
    )
    assert ok_res.used_llm is True
    assert ok_res.parsed_output is not None
    assert ok_res.parsed_output.summary == "Valid output"


def test_llm_runtime_status_hides_secrets() -> None:
    status = get_llm_runtime_status()
    assert "anthropic_api_key" not in status
    assert "secret_key" not in status
    assert status["active_mode"] in ("deterministic_only", "llm_assisted_capable")


async def test_rag_chunking_and_embedding_providers() -> None:
    cleaned = clean_text("Hello   world.\r\n\r\n\r\nSecond   paragraph.")
    assert cleaned == "Hello world.\n\nSecond paragraph."

    long_text = " ".join(f"word{i}" for i in range(150))
    chunks = chunk_text(long_text, chunk_size=120, chunk_overlap=20)
    assert len(chunks) > 2

    det_emb = DeterministicTestEmbeddingProvider(dim=384)
    vecs = await det_emb.embed_texts(["food safety packaging"])
    assert vecs is not None
    assert len(vecs[0]) == 384

    unavail = UnavailableEmbeddingProvider()
    assert await unavail.embed_texts(["test"]) is None


async def test_mcp_registry_list_and_validation() -> None:
    tools = mcp_tool_registry.list_tools()
    names = {t["name"] for t in tools}
    assert {
        "get_donation_details",
        "get_food_safety_rules",
        "retrieve_food_safety_guidance",
        "find_eligible_ngos",
        "get_transportation_status",
        "get_distribution_status",
        "get_impact_summary",
    }.issubset(names)

    class _FakeUser:
        class user:
            id = uuid.uuid4()

        def has_any_role(self, *roles):
            return False

    with pytest.raises(NotFoundError):
        await mcp_tool_registry.execute_tool(
            "nonexistent_tool", {}, db=None, current_user=_FakeUser()  # type: ignore[arg-type]
        )

    with pytest.raises(BadRequestError):
        await mcp_tool_registry.execute_tool(
            "get_donation_details", {"donation_id": "not-a-uuid"}, db=None, current_user=_FakeUser()  # type: ignore[arg-type]
        )
