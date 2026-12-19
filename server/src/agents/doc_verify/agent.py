"""Agno Reasoning Agent for ambiguous document discrepancy analysis."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any

from agno.agent import Agent

from agents.doc_verify.prompts import (
    REASONING_AGENT_INSTRUCTIONS,
    REASONING_AGENT_NAME,
    REASONING_AGENT_ROLE,
)
from agents.doc_verify.schemas.output import (
    AmbiguousDiscrepancy,
    LLMDiscrepancyAssessment,
    LLMReasoningReport,
    VerificationIssue,
)
from agents.doc_verify.schemas.rules import IssueSeverity
from agents.doc_verify.tools import DocumentVerificationToolkit
from config.settings import PlatformSettings
from shared.agno.guardrails import default_agno_guardrails
from shared.agno.model_factory import DeterministicFallbackModel, build_agno_model
from shared.security.output_guard import DEFAULT_EXTERNAL_NOTICE
from shared.security.pii_masker import mask_pii
from shared.security.prompt_injection_guard import wrap_untrusted_payload

logger = logging.getLogger(__name__)


@dataclass
class ReasoningExecutionOutput:
    report: LLMReasoningReport
    provider: str
    model: str
    fallback_used: bool
    fallback_reason: str | None = None


def build_deterministic_reasoning_report(
    discrepancies: list[AmbiguousDiscrepancy],
    *,
    reason: str = "deterministic_only_mode",
) -> LLMReasoningReport:
    """Construct a conservative structured report without invoking an external LLM."""
    assessments: list[LLMDiscrepancyAssessment] = []
    for disc in discrepancies:
        hint = f" Hint: {disc.deterministic_hint}" if disc.deterministic_hint else ""
        assessments.append(
            LLMDiscrepancyAssessment(
                discrepancy_id=disc.discrepancy_id,
                likely_explanation=(
                    f"Automated deterministic fallback ({reason}): ambiguous "
                    f"{disc.category.lower()} variance on '{disc.field_name}' between "
                    f"'{disc.left_value}' and '{disc.right_value}'.{hint}"
                ),
                risk_assessment=IssueSeverity.MEDIUM,
                recommend_human_review=True,
                suggested_verification_step=(
                    f"Manually inspect source documents ({', '.join(disc.document_ids[:4])}) "
                    f"to resolve '{disc.field_name}'."
                ),
                confidence=0.5,
            )
        )

    exec_summary = (
        f"Deterministic fallback analysis flagged {len(discrepancies)} ambiguous discrepancy(ies) "
        "for human review. No deterministic validation failures were modified."
        if discrepancies
        else "No ambiguous discrepancies required LLM reasoning."
    )
    return LLMReasoningReport(
        executive_summary=exec_summary,
        discrepancy_assessments=assessments,
        recommended_next_steps=[
            "Resolve all flagged human-in-the-loop review items.",
            "Confirm missing or mismatched documents with the borrower.",
        ]
        if discrepancies
        else ["Proceed per deterministic decision outcome."],
        disclaimers=[DEFAULT_EXTERNAL_NOTICE],
    )


def build_reasoning_agent(
    settings: PlatformSettings,
    *,
    discrepancies: list[AmbiguousDiscrepancy] | None = None,
) -> tuple[Agent, bool, str | None]:
    """Instantiate an Agno `Agent` using shared guardrails, model factory & local toolkit."""
    disc_list = discrepancies or []

    def _fallback_factory() -> tuple[str, Any]:
        rep = build_deterministic_reasoning_report(disc_list, reason="deterministic_fallback")
        return rep.model_dump_json(), rep

    model, is_fallback, fallback_reason = build_agno_model(
        settings, fallback_factory=_fallback_factory
    )
    agent = Agent(
        name=REASONING_AGENT_NAME,
        role=REASONING_AGENT_ROLE,
        model=model,
        tools=[DocumentVerificationToolkit()],
        instructions=REASONING_AGENT_INSTRUCTIONS,
        pre_hooks=default_agno_guardrails(raise_on_injection=False),
        output_schema=LLMReasoningReport,
        markdown=False,
        telemetry=False,
    )
    return agent, is_fallback, fallback_reason


def _coerce_report(
    raw_content: Any, discrepancies: list[AmbiguousDiscrepancy]
) -> LLMReasoningReport:
    if isinstance(raw_content, LLMReasoningReport):
        return raw_content
    if isinstance(raw_content, dict):
        return LLMReasoningReport.model_validate(raw_content)
    if isinstance(raw_content, str):
        text = raw_content.strip()
        if text.startswith("```"):
            lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
            text = "\n".join(lines).strip()
        return LLMReasoningReport.model_validate(json.loads(text))
    return build_deterministic_reasoning_report(discrepancies, reason="unparseable_llm_output")


async def run_ambiguous_discrepancy_reasoning(
    *,
    settings: PlatformSettings,
    application_id: str,
    discrepancies: list[AmbiguousDiscrepancy],
    deterministic_issues: list[VerificationIssue],
) -> ReasoningExecutionOutput:
    """Invoke the Agno Reasoning Agent strictly on ambiguous discrepancies with safe fallback."""
    if not discrepancies:
        return ReasoningExecutionOutput(
            report=build_deterministic_reasoning_report([], reason="no_ambiguous_discrepancies"),
            provider="deterministic_only",
            model="skipped-no-ambiguity",
            fallback_used=False,
            fallback_reason=None,
        )

    agent, is_fallback, fallback_reason = build_reasoning_agent(
        settings, discrepancies=discrepancies
    )
    model = agent.model
    model_provider = str(getattr(model, "provider", None) or settings.llm_primary_provider)
    model_id = str(getattr(model, "id", None) or settings.llm_primary_model)

    payload = {
        "application_id": application_id,
        "locked_deterministic_issue_counts": {
            "CRITICAL": sum(1 for i in deterministic_issues if i.severity.value == "CRITICAL"),
            "HIGH": sum(1 for i in deterministic_issues if i.severity.value == "HIGH"),
            "MEDIUM": sum(1 for i in deterministic_issues if i.severity.value == "MEDIUM"),
            "LOW": sum(1 for i in deterministic_issues if i.severity.value == "LOW"),
        },
        "ambiguous_discrepancies": [
            json.loads(mask_pii(d.model_dump_json())) for d in discrepancies
        ],
    }
    prompt = (
        "Analyze ONLY the ambiguous discrepancies below. Do NOT override deterministic "
        "failures, do NOT modify source values, and do NOT claim official government "
        "verification.\n\n"
        f"{wrap_untrusted_payload(payload)}"
    )

    if isinstance(model, DeterministicFallbackModel):
        return ReasoningExecutionOutput(
            report=build_deterministic_reasoning_report(
                discrepancies, reason=fallback_reason or "deterministic_only"
            ),
            provider=model_provider,
            model=model_id,
            fallback_used=is_fallback,
            fallback_reason=fallback_reason,
        )

    try:
        run_out = await asyncio.wait_for(
            agent.arun(prompt),
            timeout=settings.llm_timeout_seconds,
        )
        parsed = getattr(run_out, "content", None)
        return ReasoningExecutionOutput(
            report=_coerce_report(parsed, discrepancies),
            provider=model_provider,
            model=model_id,
            fallback_used=False,
            fallback_reason=None,
        )
    except Exception as exc:  # noqa: BLE001 - explicit logged fallback
        err_reason = f"llm_runtime_fallback: {type(exc).__name__}"
        logger.warning(
            "Agno reasoning agent fell back for %s (%s): %s",
            application_id,
            err_reason,
            exc,
        )
        return ReasoningExecutionOutput(
            report=build_deterministic_reasoning_report(discrepancies, reason=err_reason),
            provider="deterministic_only",
            model="crednexus-deterministic-v1",
            fallback_used=True,
            fallback_reason=err_reason,
        )
