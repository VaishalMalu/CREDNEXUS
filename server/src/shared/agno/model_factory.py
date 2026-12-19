"""Centralized Agno Model factory supporting Ollama, OpenAI, Google, & deterministic fallback."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from agno.models.base import Model as AgnoBaseModel
from agno.models.response import ModelResponse as AgnoModelResponse

from config.settings import PlatformSettings

logger = logging.getLogger(__name__)


@dataclass
class DeterministicFallbackModel(AgnoBaseModel):
    """Agno-compatible Model returned when deterministic_only mode is set or LLM init fails."""

    id: str = "crednexus-deterministic-v1"
    name: str | None = "DeterministicFallbackModel"
    provider: str | None = "deterministic_only"
    fallback_reason: str = "deterministic_only_mode"
    response_factory: Callable[[], tuple[str, Any]] | None = field(default=None, repr=False)

    def _build_response(self) -> AgnoModelResponse:
        if self.response_factory is not None:
            content, parsed = self.response_factory()
            return AgnoModelResponse(role="assistant", content=content, parsed=parsed)
        return AgnoModelResponse(
            role="assistant",
            content=f'{{"fallback_reason": "{self.fallback_reason}"}}',
        )

    def invoke(self, *args: Any, **kwargs: Any) -> AgnoModelResponse:
        return self._build_response()

    async def ainvoke(self, *args: Any, **kwargs: Any) -> AgnoModelResponse:
        return self._build_response()

    def invoke_stream(self, *args: Any, **kwargs: Any) -> Iterator[AgnoModelResponse]:
        yield self._build_response()

    async def ainvoke_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[AgnoModelResponse]:
        yield self._build_response()

    def _parse_provider_response(self, response: Any, **kwargs: Any) -> AgnoModelResponse:
        return self._build_response()

    def _parse_provider_response_delta(self, response_delta: Any) -> AgnoModelResponse:
        return self._build_response()


def build_agno_model(
    settings: PlatformSettings,
    *,
    fallback_factory: Callable[[], tuple[str, Any]] | None = None,
) -> tuple[AgnoBaseModel, bool, str | None]:
    """Create the configured Agno `Model` or explicitly fall back to deterministic mode.

    Returns `(model, is_fallback, fallback_reason)`.
    """
    provider = settings.llm_primary_provider
    if not settings.enable_llm_reasoning or provider == "deterministic_only":
        reason = (
            "llm_reasoning_disabled"
            if not settings.enable_llm_reasoning
            else "configured_deterministic_only"
        )
        return (
            DeterministicFallbackModel(
                fallback_reason=reason,
                response_factory=fallback_factory,
            ),
            provider != "deterministic_only",
            reason,
        )

    if provider == "ollama":
        try:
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
        except Exception as exc:  # noqa: BLE001 - explicit logged fallback
            reason = f"ollama_model_init_failed: {type(exc).__name__}"
            logger.warning("Falling back to deterministic model (%s)", reason)
            return (
                DeterministicFallbackModel(
                    fallback_reason=reason, response_factory=fallback_factory
                ),
                True,
                reason,
            )

    if provider in ("openai", "openai_compatible"):
        if not settings.openai_api_key:
            reason = "openai_api_key_missing"
            return (
                DeterministicFallbackModel(
                    fallback_reason=reason, response_factory=fallback_factory
                ),
                True,
                reason,
            )
        try:
            from agno.models.openai import OpenAIChat  # type: ignore

            kwargs: dict[str, Any] = {
                "id": settings.llm_primary_model,
                "api_key": settings.openai_api_key,
                "temperature": 0.1,
            }
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            return OpenAIChat(**kwargs), False, None
        except Exception as exc:  # noqa: BLE001 - explicit logged fallback
            reason = f"openai_model_init_failed: {type(exc).__name__}"
            logger.warning("Falling back to deterministic model (%s)", reason)
            return (
                DeterministicFallbackModel(
                    fallback_reason=reason, response_factory=fallback_factory
                ),
                True,
                reason,
            )

    if provider == "google":
        if not settings.google_api_key:
            reason = "google_api_key_missing"
            return (
                DeterministicFallbackModel(
                    fallback_reason=reason, response_factory=fallback_factory
                ),
                True,
                reason,
            )
        try:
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
            reason = f"google_model_init_failed: {type(exc).__name__}"
            logger.warning("Falling back to deterministic model (%s)", reason)
            return (
                DeterministicFallbackModel(
                    fallback_reason=reason, response_factory=fallback_factory
                ),
                True,
                reason,
            )

    return (
        DeterministicFallbackModel(
            fallback_reason=f"unknown_provider:{provider}", response_factory=fallback_factory
        ),
        True,
        f"unknown_provider:{provider}",
    )
