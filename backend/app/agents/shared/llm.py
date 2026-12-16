"""Provider-independent LLM integration with deterministic fallback (Phase 10)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


@dataclass(frozen=True)
class LLMCallResult(Generic[TModel]):
    """Outcome of an LLM-assisted call, including honest fallback disclosure."""

    used_llm: bool
    provider: str
    model: str | None
    parsed_output: TModel | None
    raw_text: str | None = None
    fallback_reason: str | None = None


class LLMProvider(Protocol):
    """Protocol for pluggable LLM providers."""

    provider_name: str

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 1024,
    ) -> str:
        """Return a JSON string from the LLM provider."""


class AnthropicLLMProvider:
    """Anthropic Messages API provider using AsyncAnthropic."""

    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout_s: int, max_retries: int) -> None:
        self._model = model
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            timeout=float(timeout_s),
            max_retries=max_retries,
        )

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 1024,
    ) -> str:
        msg = await self._client.messages.create(
            model=self._model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        parts: list[str] = []
        for block in msg.content:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                parts.append(text)
        return "\n".join(parts).strip()


class LLMGateway:
    """Validates LLM availability, handles timeouts/rate-limits/malformed outputs, and falls back."""

    def __init__(self, provider: LLMProvider | None = None) -> None:
        self._custom_provider = provider

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        requested_mode: str = "deterministic",
        max_tokens: int = 1024,
    ) -> LLMCallResult[TModel]:
        settings = get_settings()

        if requested_mode != "llm_assisted":
            return LLMCallResult(
                used_llm=False,
                provider="deterministic",
                model=None,
                parsed_output=None,
                fallback_reason="Deterministic mode requested.",
            )

        if self._custom_provider is None and (
            settings.llm_provider == "deterministic" or not settings.llm_available
        ):
            return LLMCallResult(
                used_llm=False,
                provider="deterministic",
                model=None,
                parsed_output=None,
                fallback_reason="LLM provider disabled or API key not configured.",
            )

        provider = self._custom_provider or AnthropicLLMProvider(
            api_key=settings.anthropic_api_key.get_secret_value(),
            model=settings.anthropic_model,
            timeout_s=settings.llm_timeout_s,
            max_retries=settings.llm_max_retries,
        )
        model_name = settings.anthropic_model if self._custom_provider is None else "custom"

        try:
            raw_text = await provider.complete_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_tokens=max_tokens,
            )
            data: Any = json.loads(raw_text)
            parsed = response_model.model_validate(data)
            logger.info("LLM call succeeded provider=%s model=%s", provider.provider_name, model_name)
            return LLMCallResult(
                used_llm=True,
                provider=provider.provider_name,
                model=model_name,
                parsed_output=parsed,
                raw_text=raw_text,
            )
        except anthropic.APITimeoutError:
            reason = "LLM request timed out; fell back to deterministic processing."
        except anthropic.RateLimitError:
            reason = "LLM rate limit reached; fell back to deterministic processing."
        except anthropic.APIError as exc:
            reason = f"LLM provider error ({type(exc).__name__}); fell back to deterministic processing."
        except (json.JSONDecodeError, ValidationError) as exc:
            reason = f"LLM output failed schema validation ({type(exc).__name__}); fell back to deterministic processing."
        except TimeoutError:
            reason = "LLM request timed out; fell back to deterministic processing."
        except Exception as exc:
            reason = f"LLM call failed ({type(exc).__name__}); fell back to deterministic processing."

        logger.warning("LLM fallback triggered provider=%s reason=%s", provider.provider_name, reason)
        return LLMCallResult(
            used_llm=False,
            provider="deterministic",
            model=None,
            parsed_output=None,
            fallback_reason=reason,
        )


def get_llm_runtime_status() -> dict[str, Any]:
    """Return non-secret LLM and embedding runtime configuration status."""
    settings = get_settings()
    return {
        "llm_provider": settings.llm_provider,
        "llm_enabled": settings.llm_enabled,
        "llm_available": settings.llm_available,
        "model": settings.anthropic_model if settings.llm_available else None,
        "timeout_s": settings.llm_timeout_s,
        "max_retries": settings.llm_max_retries,
        "embedding_provider": settings.embedding_provider,
        "embedding_dim": settings.embedding_dim,
        "active_mode": "llm_assisted_capable" if settings.llm_available else "deterministic_only",
    }
