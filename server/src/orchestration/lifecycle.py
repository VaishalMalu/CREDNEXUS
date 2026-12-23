"""Shared four-stage Agno workflow lifecycle helpers for CredNexus specialist agents.

Every specialist agent follows the same four-stage native Agno Workflow pattern:
1. ``security``: scan untrusted document/payload text for prompt injection.
2. ``deterministic``: run pure Python validation and financial/business calculations.
3. ``reasoning`` (conditional): invoke a native Agno ``Agent`` only when enabled and needed.
4. ``finalization``: enforce immutability/locks and produce the typed execution output.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from config import PlatformSettings
from infrastructure.security import scan_document_fields
from orchestration.models import DeterministicFallbackModel, build_agno_model

try:
    from agno.workflow import Condition, Step, StepInput, StepOutput, Workflow  # type: ignore

    _WORKFLOW_AVAILABLE = True
except ImportError:
    Condition = None  # type: ignore[assignment]
    Step = None  # type: ignore[assignment]
    StepInput = Any  # type: ignore[assignment,misc]
    StepOutput = Any  # type: ignore[assignment,misc]
    Workflow = None  # type: ignore[assignment]
    _WORKFLOW_AVAILABLE = False

logger = logging.getLogger(__name__)

ReportT = TypeVar("ReportT", bound=BaseModel)


@dataclass
class ReasoningRunResult(Generic[ReportT]):
    """Standardized result wrapper returned by every agent's conditional LLM reasoning stage."""

    report: ReportT
    provider: str
    model: str
    fallback_used: bool
    fallback_reason: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0


def scan_text_fields_for_injection(
    entries: list[tuple[Any, str]],
) -> list[str]:
    """Scan `(value, field_prefix)` pairs with the centralized prompt-injection guard."""
    flags: list[str] = []
    for value, prefix in entries:
        if not value:
            continue
        found, _ = scan_document_fields(value, field_prefix=prefix)
        flags.extend(found)
    return flags


def coerce_structured_report(
    raw: Any,
    schema_cls: type[ReportT],
    fallback_factory: Callable[[str], ReportT],
    *,
    allow_raw_text_wrap: Callable[[str], ReportT] | None = None,
) -> ReportT:
    """Coerce raw Agno output (model, dict, or fenced JSON string) into `schema_cls`."""
    if isinstance(raw, schema_cls):
        return raw
    if isinstance(raw, dict):
        return schema_cls.model_validate(raw)
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            end = -1 if lines and lines[-1].strip().startswith("```") else len(lines)
            text = "\n".join(lines[1:end]).strip()
        try:
            return schema_cls.model_validate(json.loads(text))
        except Exception as exc:  # noqa: BLE001 - controlled fallback when LLM omits valid JSON
            logger.debug("Structured coercion failed for %s: %s", schema_cls.__name__, exc)
            if allow_raw_text_wrap is not None:
                return allow_raw_text_wrap(text)
    return fallback_factory("unparseable_llm_output")


async def run_conditional_reasoning(
    *,
    settings: PlatformSettings,
    agent_builder: Callable[[PlatformSettings, Any], Any],
    prompt: str,
    schema_cls: type[ReportT],
    fallback_factory: Callable[[str], ReportT],
    allow_raw_text_wrap: Callable[[str], ReportT] | None = None,
    context_label: str = "agent",
    failure_prefix: str = "llm_runtime_fallback",
) -> ReasoningRunResult[ReportT]:
    """Execute a native Agno specialist ``Agent`` with deterministic fallback and timeout."""

    def _model_fallback() -> tuple[str, Any]:
        rep = fallback_factory("deterministic_fallback")
        return rep.model_dump_json(), rep

    model, is_fb, fb_reason = build_agno_model(settings, fallback_factory=_model_fallback)
    provider = str(getattr(model, "provider", None) or settings.llm_primary_provider)
    model_id = str(getattr(model, "id", None) or settings.llm_primary_model)

    if isinstance(model, DeterministicFallbackModel):
        rep = fallback_factory(fb_reason or "deterministic_only")
        token_est = max(1, len(prompt.split()))
        return ReasoningRunResult(
            report=rep,
            provider=provider,
            model=model_id,
            fallback_used=is_fb,
            fallback_reason=fb_reason,
            tokens_in=token_est,
            tokens_out=max(1, len(rep.model_dump_json().split())),
        )

    agent = agent_builder(settings, model)
    try:
        run_out = await asyncio.wait_for(agent.arun(prompt), timeout=settings.llm_timeout_seconds)
        report = coerce_structured_report(
            getattr(run_out, "content", None),
            schema_cls,
            fallback_factory,
            allow_raw_text_wrap=allow_raw_text_wrap,
        )
        return ReasoningRunResult(
            report=report,
            provider=provider,
            model=model_id,
            fallback_used=False,
            tokens_in=max(1, len(prompt.split())),
            tokens_out=max(1, len(report.model_dump_json().split())),
        )
    except Exception as exc:  # noqa: BLE001 - explicit logged fallback to deterministic output
        reason = f"{failure_prefix}: {type(exc).__name__}"
        logger.warning("Reasoning fell back for %s (%s): %s", context_label, reason, exc)
        rep = fallback_factory(reason)
        return ReasoningRunResult(
            report=rep,
            provider="deterministic_only",
            model=DeterministicFallbackModel().id,
            fallback_used=True,
            fallback_reason=reason,
            tokens_in=max(1, len(prompt.split())),
            tokens_out=max(1, len(rep.model_dump_json().split())),
        )


def build_four_stage_workflow(
    *,
    name: str,
    description: str,
    security_step: Callable[[StepInput], StepOutput],
    deterministic_step: Callable[[StepInput], StepOutput],
    should_run_reasoning: Callable[[Any], bool],
    reasoning_step: Callable[[StepInput], Any],
    finalization_step: Callable[[StepInput], StepOutput],
    deterministic_step_name: str = "deterministic_processing",
    reasoning_step_name: str = "agno_reasoning_agent",
    finalization_step_name: str = "enforce_and_finalize",
) -> Any:
    """Build a native Agno ``Workflow`` following the standard 4-stage lifecycle."""
    if not _WORKFLOW_AVAILABLE or Workflow is None or Step is None or Condition is None:
        raise RuntimeError("Agno workflow package is unavailable; ensure agno is installed.")
    return Workflow(
        name=name,
        description=description,
        telemetry=False,
        steps=[
            Step(name="security_scan", executor=security_step),
            Step(name=deterministic_step_name, executor=deterministic_step),
            Condition(
                name="conditional_llm_reasoning",
                evaluator=should_run_reasoning,
                steps=[Step(name=reasoning_step_name, executor=reasoning_step)],
            ),
            Step(name=finalization_step_name, executor=finalization_step),
        ],
    )


__all__ = [
    "ReasoningRunResult",
    "build_four_stage_workflow",
    "coerce_structured_report",
    "run_conditional_reasoning",
    "scan_text_fields_for_injection",
]
