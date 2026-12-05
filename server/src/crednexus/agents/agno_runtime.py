"""Agno Agent & Team Runtime Adapter for CredNexus.

Bridges ``agno.agent.Agent`` and ``agno.team.Team`` (Agno 3.2+) with
CredNexus's ``LLMProviderRouter`` so every specialist and the orchestrator
team run through Agno's native execution lifecycle (``arun``) with PII
masking, prompt-injection defense, Ollama/OpenAI-compatible HTTP routing,
and explicit deterministic fallback—without requiring optional third-party
SDK packages.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from typing import Any

from crednexus.infrastructure.llm.provider import LLMProviderRouter, LLMResponse
from crednexus.shared.config import get_settings

try:
    from agno.agent import Agent as AgnoAgent  # type: ignore
    from agno.models.base import Model as AgnoBaseModel  # type: ignore
    from agno.models.response import ModelResponse as AgnoModelResponse  # type: ignore
    from agno.team import Team as AgnoTeam  # type: ignore

    AGNO_AVAILABLE = True
except Exception:
    AgnoAgent = None  # type: ignore[assignment]
    AgnoBaseModel = object  # type: ignore[assignment,misc]
    AgnoModelResponse = None  # type: ignore[assignment]
    AgnoTeam = None  # type: ignore[assignment]
    AGNO_AVAILABLE = False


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
                role = getattr(msg, "role", None) or (msg.get("role") if isinstance(msg, dict) else "user")
                raw_content = getattr(msg, "content", None) if not isinstance(msg, dict) else msg.get("content")
                text = str(raw_content or "").strip()
                if not text:
                    continue
                if role in ("system", "developer"):
                    system_parts.append(text)
                elif role == "user":
                    user_parts.append(text)
            sys_prompt = "\n".join(system_parts) or (
                "You are a CredNexus MSME underwriting specialist. Never alter deterministic numbers."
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


def build_agno_specialist(
    name: str,
    instructions: str,
    llm_router: LLMProviderRouter | None = None,
) -> Any | None:
    """Instantiate an Agno ``Agent`` wired to ``CredNexusAgnoModel``."""
    if not AGNO_AVAILABLE or AgnoAgent is None:
        return None
    settings = get_settings()
    model = CredNexusAgnoModel(
        id=settings.llm_primary_model,
        name=f"{name}Model",
        provider=settings.llm_primary_provider,
        llm_router=llm_router or LLMProviderRouter(),
    )
    return AgnoAgent(
        name=name,
        model=model,
        instructions=instructions,
        markdown=False,
    )


def build_agno_orchestrator_team(
    members: list[Any],
    llm_router: LLMProviderRouter | None = None,
) -> Any | None:
    """Instantiate an Agno ``Team`` coordinating all underwriting specialists."""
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
        name="CredNexusUnderwritingTeam",
        members=valid_members,
        model=model,
        instructions=(
            "Coordinate specialist MSME underwriting agents over the shared blackboard "
            "and synthesize deterministic evidence without altering computed numbers."
        ),
        markdown=False,
    )


async def run_agno_specialist(
    agno_agent: Any | None,
    *,
    system_prompt: str,
    user_prompt: str,
    deterministic_summary: str,
    llm_router: LLMProviderRouter,
) -> LLMResponse:
    """Execute ``agno_agent.arun(...)`` and return verified ``LLMResponse`` telemetry."""
    if agno_agent is not None and AGNO_AVAILABLE:
        model = getattr(agno_agent, "model", None)
        if isinstance(model, CredNexusAgnoModel):
            model.deterministic_summary = deterministic_summary
            model.last_llm_response = None
        try:
            run_output = await agno_agent.arun(user_prompt)
            if isinstance(model, CredNexusAgnoModel) and model.last_llm_response is not None:
                return model.last_llm_response
            content = str(getattr(run_output, "content", "") or "").strip() or deterministic_summary
            return LLMResponse(
                content=content,
                provider=str(getattr(model, "provider", None) or "agno_runtime"),
                model=str(getattr(model, "id", None) or "agno-agent"),
                fallback_level="primary",
                latency_ms=0,
                tokens_in=max(1, len(user_prompt.split())),
                tokens_out=max(1, len(content.split())),
            )
        except Exception:
            pass

    return await llm_router.generate_explanation(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        deterministic_summary=deterministic_summary,
    )
