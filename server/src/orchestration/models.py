"""Consolidated Agno Model Factory, Router Adapter, and Team/Workflow Builders.

Unifies the previously separate ``agno_models.py`` and ``runtime.py`` modules so
every specialist agent and the orchestrator share a single model initialization,
fallback, and native Agno construction path.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from config import PlatformSettings, get_platform_settings, get_settings
from infrastructure.llm.provider import LLMProviderRouter, LLMResponse

logger = logging.getLogger(__name__)

try:
    from agno.agent import Agent as AgnoAgent  # type: ignore
    from agno.models.base import Model as AgnoBaseModel  # type: ignore
    from agno.models.response import ModelResponse as AgnoModelResponse  # type: ignore
    from agno.team import Team as AgnoTeam  # type: ignore
    from agno.workflow import Workflow as AgnoWorkflow  # type: ignore

    AGNO_AVAILABLE = True
except ImportError:
    AgnoAgent = None  # type: ignore[assignment]
    AgnoBaseModel = object  # type: ignore[assignment,misc]
    AgnoModelResponse = None  # type: ignore[assignment]
    AgnoTeam = None  # type: ignore[assignment]
    AgnoWorkflow = None  # type: ignore[assignment]
    AGNO_AVAILABLE = False


@dataclass
class DeterministicFallbackModel(AgnoBaseModel):  # type: ignore[misc]
    """Agno-compatible fallback model when deterministic mode is set or LLM init fails."""

    id: str = "crednexus-deterministic-v1"
    name: str | None = "DeterministicFallbackModel"
    provider: str | None = "deterministic_only"
    fallback_reason: str = "deterministic_only_mode"
    response_factory: Callable[[], tuple[str, Any]] | None = field(default=None, repr=False)

    def _build(self) -> Any:
        if self.response_factory is not None:
            content, parsed = self.response_factory()
            if AGNO_AVAILABLE and AgnoModelResponse is not None:
                return AgnoModelResponse(role="assistant", content=content, parsed=parsed)
            return content
        body = f'{{"fallback_reason": "{self.fallback_reason}"}}'
        if AGNO_AVAILABLE and AgnoModelResponse is not None:
            return AgnoModelResponse(role="assistant", content=body)
        return body

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return self._build()

    async def ainvoke(self, *args: Any, **kwargs: Any) -> Any:
        return self._build()

    def invoke_stream(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
        yield self._build()

    async def ainvoke_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        yield self._build()

    def _parse_provider_response(self, response: Any, **kwargs: Any) -> Any:
        return self._build()

    def _parse_provider_response_delta(self, response_delta: Any) -> Any:
        return self._build()


if AGNO_AVAILABLE:

    @dataclass
    class CredNexusAgnoModel(AgnoBaseModel):  # type: ignore[misc]
        """Agno ``Model`` adapter backed by ``LLMProviderRouter``."""

        id: str = field(default_factory=lambda: get_settings().llm_primary_model)
        name: str | None = "CredNexusLLMRouter"
        provider: str | None = "crednexus_router"
        llm_router: LLMProviderRouter = field(default_factory=LLMProviderRouter)
        deterministic_summary: str = ""
        last_llm_response: LLMResponse | None = field(default=None, init=False, repr=False)

        def _extract_prompts(self, messages: list[Any]) -> tuple[str, str]:
            system_parts: list[str] = []
            user_parts: list[str] = []
            for msg in messages or []:
                role = getattr(msg, "role", None) or (
                    msg.get("role") if isinstance(msg, dict) else "user"
                )
                raw_content = (
                    getattr(msg, "content", None)
                    if not isinstance(msg, dict)
                    else msg.get("content")
                )
                text = str(raw_content or "").strip()
                if not text:
                    continue
                if role in ("system", "developer"):
                    system_parts.append(text)
                elif role == "user":
                    user_parts.append(text)
            sys_prompt = "\n".join(system_parts) or (
                "You are a CredNexus MSME underwriting specialist. "
                "Never alter deterministic numbers."
            )
            usr_prompt = "\n".join(user_parts) or self.deterministic_summary
            return sys_prompt, usr_prompt

        def invoke(self, *args: Any, **kwargs: Any) -> Any:
            messages = kwargs.get("messages") or (args[0] if args else [])
            _, user_prompt = self._extract_prompts(messages)
            summary = self.deterministic_summary or user_prompt
            resp = LLMResponse(
                content=summary,
                provider="deterministic_rules",
                model="crednexus-deterministic-fallback-v1",
                fallback_level="explicit_fallback",
                latency_ms=0,
                tokens_in=max(1, len(user_prompt.split())),
                tokens_out=max(1, len(summary.split())),
                fallback_reason="sync_invoke_fallback",
            )
            self.last_llm_response = resp
            return AgnoModelResponse(role="assistant", content=resp.content)

        async def ainvoke(self, *args: Any, **kwargs: Any) -> Any:
            messages = kwargs.get("messages") or (args[0] if args else [])
            system_prompt, user_prompt = self._extract_prompts(messages)
            summary = self.deterministic_summary or user_prompt
            resp = await self.llm_router.generate_explanation(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                deterministic_summary=summary,
            )
            self.last_llm_response = resp
            return AgnoModelResponse(
                role="assistant",
                content=resp.content,
                input_tokens=resp.tokens_in,
                output_tokens=resp.tokens_out,
                total_tokens=resp.tokens_in + resp.tokens_out,
            )

        def invoke_stream(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
            yield self.invoke(*args, **kwargs)

        async def ainvoke_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            yield await self.ainvoke(*args, **kwargs)

        def _parse_provider_response(self, response: Any, **kwargs: Any) -> Any:
            return AgnoModelResponse(role="assistant", content=str(response))

        def _parse_provider_response_delta(self, response_delta: Any) -> Any:
            return AgnoModelResponse(role="assistant", content=str(response_delta))

else:

    class CredNexusAgnoModel:  # pragma: no cover - fallback when agno absent
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.last_llm_response: LLMResponse | None = None


def resolve_platform_settings(settings: PlatformSettings | None = None) -> PlatformSettings:
    """Resolve PlatformSettings, honoring main app `deterministic_rules` when set."""
    if settings is not None:
        return settings
    platform_cfg = get_platform_settings()
    app_cfg = get_settings()
    if app_cfg.llm_primary_provider == "deterministic_rules":
        return platform_cfg.model_copy(
            update={"llm_primary_provider": "deterministic_only", "enable_llm_reasoning": False}
        )
    return platform_cfg


def build_agno_model(
    settings: PlatformSettings | None = None,
    *,
    fallback_factory: Callable[[], tuple[str, Any]] | None = None,
) -> tuple[Any, bool, str | None]:
    """Return `(model, is_fallback, fallback_reason)` for the configured provider."""
    cfg = resolve_platform_settings(settings)
    provider = cfg.llm_primary_provider

    def _fallback(reason: str, is_fb: bool = True) -> tuple[Any, bool, str]:
        if is_fb:
            logger.warning("Falling back to deterministic model (%s)", reason)
        return (
            DeterministicFallbackModel(fallback_reason=reason, response_factory=fallback_factory),
            is_fb,
            reason,
        )

    if not cfg.enable_llm_reasoning or provider in ("deterministic_only", "deterministic_rules"):
        reason = (
            "llm_reasoning_disabled"
            if not cfg.enable_llm_reasoning
            else "configured_deterministic_only"
        )
        return _fallback(reason, is_fb=provider not in ("deterministic_only", "deterministic_rules"))

    try:
        if provider == "ollama":
            from agno.models.ollama import Ollama  # type: ignore

            return (
                Ollama(
                    id=cfg.llm_primary_model,
                    host=cfg.ollama_base_url,
                    options={"temperature": 0.1},
                ),
                False,
                None,
            )
        if provider in ("openai", "openai_compatible"):
            if not cfg.openai_api_key:
                return _fallback("openai_api_key_missing")
            from agno.models.openai import OpenAIChat  # type: ignore

            kwargs: dict[str, Any] = {
                "id": cfg.llm_primary_model,
                "api_key": cfg.openai_api_key,
                "temperature": 0.1,
            }
            if cfg.openai_base_url:
                kwargs["base_url"] = cfg.openai_base_url
            return OpenAIChat(**kwargs), False, None
        if provider == "google":
            if not cfg.google_api_key:
                return _fallback("google_api_key_missing")
            from agno.models.google import Gemini  # type: ignore

            return (
                Gemini(
                    id=cfg.llm_primary_model,
                    api_key=cfg.google_api_key,
                    temperature=0.1,
                ),
                False,
                None,
            )
    except Exception as exc:  # noqa: BLE001 - explicit logged fallback
        return _fallback(f"{provider}_model_init_failed: {type(exc).__name__}")

    return _fallback(f"unknown_provider:{provider}")


def build_agno_specialist(
    name: str,
    instructions: str | list[str],
    llm_router: LLMProviderRouter | None = None,
    *,
    role: str | None = None,
    model: Any | None = None,
    tools: Sequence[Any] | None = None,
    pre_hooks: Sequence[Any] | None = None,
    output_schema: type[Any] | None = None,
    telemetry: bool = False,
) -> Any | None:
    """Instantiate a native Agno ``Agent`` with optional tools, guardrails, and schema."""
    if not AGNO_AVAILABLE or AgnoAgent is None:
        return None
    if model is None:
        settings = get_settings()
        model = CredNexusAgnoModel(
            id=settings.llm_primary_model,
            name=f"{name}Model",
            provider=settings.llm_primary_provider,
            llm_router=llm_router or LLMProviderRouter(),
        )
    kwargs: dict[str, Any] = {
        "name": name,
        "model": model,
        "instructions": instructions,
        "markdown": False,
        "telemetry": telemetry,
    }
    if role is not None:
        kwargs["role"] = role
    if tools:
        kwargs["tools"] = list(tools)
    if pre_hooks:
        kwargs["pre_hooks"] = list(pre_hooks)
    if output_schema is not None:
        kwargs["output_schema"] = output_schema
    return AgnoAgent(**kwargs)


def build_agno_orchestrator_team(
    members: list[Any],
    llm_router: LLMProviderRouter | None = None,
    *,
    name: str = "CredNexusUnderwritingTeam",
    instructions: str | None = None,
    telemetry: bool = False,
) -> Any | None:
    """Instantiate a native Agno ``Team`` coordinating all registered specialists."""
    if not AGNO_AVAILABLE or AgnoTeam is None:
        return None
    valid_members = [m for m in members if m is not None]
    if not valid_members:
        return None
    settings = get_settings()
    model = CredNexusAgnoModel(
        id=settings.llm_primary_model,
        name="MasterOrchestratorTeamModel",
        provider=settings.llm_primary_provider,
        llm_router=llm_router or LLMProviderRouter(),
    )
    return AgnoTeam(
        name=name,
        members=valid_members,
        model=model,
        instructions=instructions
        or (
            "Coordinate registered MSME underwriting specialist agents over the shared "
            "blackboard and synthesize deterministic evidence without altering computed numbers."
        ),
        markdown=False,
        telemetry=telemetry,
    )


def build_agno_workflow(
    name: str,
    steps: list[Any],
    *,
    description: str = "",
) -> Any | None:
    """Instantiate a native Agno ``Workflow`` when Agno is installed."""
    if not AGNO_AVAILABLE or AgnoWorkflow is None:
        return None
    return AgnoWorkflow(name=name, description=description, steps=steps, telemetry=False)
