"""Shared Agno guardrails and model factory for all agents."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from agno.guardrails import BaseGuardrail
from agno.models.base import Model as AgnoBaseModel
from agno.models.response import ModelResponse as AgnoModelResponse

from config import PlatformSettings
from shared.security.pii_masker import mask_pii
from shared.security.prompt_injection_guard import scan_untrusted_text

logger = logging.getLogger(__name__)


class PromptInjectionGuardrail(BaseGuardrail):
    """Sanitizes untrusted text entering any Agno agent against OWASP LLM01 directives."""

    def __init__(self, *, raise_on_detect: bool = False) -> None:
        self.raise_on_detect = raise_on_detect
        self.last_matched_rules: list[str] = []

    def check(self, run_input: Any) -> None:
        raw = getattr(run_input, "input_content", None)
        if isinstance(raw, str):
            res = scan_untrusted_text(raw, raise_on_detect=self.raise_on_detect)
            self.last_matched_rules = list(res.matched_rules)
            run_input.input_content = res.sanitized_text

    async def async_check(self, run_input: Any) -> None:
        self.check(run_input)


class PIIGuardrail(BaseGuardrail):
    """Masks Indian PII (PAN, GSTIN, Aadhaar, phone, email, account) before LLM calls."""

    def check(self, run_input: Any) -> None:
        raw = getattr(run_input, "input_content", None)
        if isinstance(raw, str):
            run_input.input_content = mask_pii(raw)

    async def async_check(self, run_input: Any) -> None:
        self.check(run_input)


def default_agno_guardrails(*, raise_on_injection: bool = False) -> list[BaseGuardrail]:
    """Ordered pre-hooks: prompt-injection sanitization first, then PII masking."""
    return [PromptInjectionGuardrail(raise_on_detect=raise_on_injection), PIIGuardrail()]


@dataclass
class DeterministicFallbackModel(AgnoBaseModel):
    """Agno-compatible fallback model when deterministic_only mode is set or LLM init fails."""

    id: str = "crednexus-deterministic-v1"
    name: str | None = "DeterministicFallbackModel"
    provider: str | None = "deterministic_only"
    fallback_reason: str = "deterministic_only_mode"
    response_factory: Callable[[], tuple[str, Any]] | None = field(default=None, repr=False)

    def _build(self) -> AgnoModelResponse:
        if self.response_factory is not None:
            content, parsed = self.response_factory()
            return AgnoModelResponse(role="assistant", content=content, parsed=parsed)
        return AgnoModelResponse(
            role="assistant",
            content=f'{{"fallback_reason": "{self.fallback_reason}"}}',
        )

    def invoke(self, *args: Any, **kwargs: Any) -> AgnoModelResponse:
        return self._build()

    async def ainvoke(self, *args: Any, **kwargs: Any) -> AgnoModelResponse:
        return self._build()

    def invoke_stream(self, *args: Any, **kwargs: Any) -> Iterator[AgnoModelResponse]:
        yield self._build()

    async def ainvoke_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[AgnoModelResponse]:
        yield self._build()

    def _parse_provider_response(self, response: Any, **kwargs: Any) -> AgnoModelResponse:
        return self._build()

    def _parse_provider_response_delta(self, response_delta: Any) -> AgnoModelResponse:
        return self._build()


def build_agno_model(
    settings: PlatformSettings,
    *,
    fallback_factory: Callable[[], tuple[str, Any]] | None = None,
) -> tuple[AgnoBaseModel, bool, str | None]:
    """Return `(model, is_fallback, fallback_reason)` for the configured provider."""
    provider = settings.llm_primary_provider

    def _fallback(reason: str, is_fb: bool = True) -> tuple[AgnoBaseModel, bool, str]:
        if is_fb:
            logger.warning("Falling back to deterministic model (%s)", reason)
        return (
            DeterministicFallbackModel(fallback_reason=reason, response_factory=fallback_factory),
            is_fb,
            reason,
        )

    if not settings.enable_llm_reasoning or provider == "deterministic_only":
        reason = (
            "llm_reasoning_disabled"
            if not settings.enable_llm_reasoning
            else "configured_deterministic_only"
        )
        return _fallback(reason, is_fb=provider != "deterministic_only")

    try:
        if provider == "ollama":
            from agno.models.ollama import Ollama  # type: ignore

            return (
                Ollama(
                    id=settings.llm_primary_model,
                    host=settings.ollama_base_url,
                    options={"temperature": 0.1},
                ),
                False,
                None,
            )
        if provider in ("openai", "openai_compatible"):
            if not settings.openai_api_key:
                return _fallback("openai_api_key_missing")
            from agno.models.openai import OpenAIChat  # type: ignore

            kwargs: dict[str, Any] = {
                "id": settings.llm_primary_model,
                "api_key": settings.openai_api_key,
                "temperature": 0.1,
            }
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            return OpenAIChat(**kwargs), False, None
        if provider == "google":
            if not settings.google_api_key:
                return _fallback("google_api_key_missing")
            from agno.models.google import Gemini  # type: ignore

            return (
                Gemini(
                    id=settings.llm_primary_model,
                    api_key=settings.google_api_key,
                    temperature=0.1,
                ),
                False,
                None,
            )
    except Exception as exc:  # noqa: BLE001 - explicit logged fallback
        return _fallback(f"{provider}_model_init_failed: {type(exc).__name__}")

    return _fallback(f"unknown_provider:{provider}")
