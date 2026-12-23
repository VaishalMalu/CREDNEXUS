"""Stage 3 (Conditional LLM Reasoning): advisory analysis of ambiguous discrepancies."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from agents.doc_verify.schemas import (
    AmbiguousDiscrepancy,
    ExternalVerificationFlags,
    IssueSeverity,
    LLMDiscrepancyAssessment,
    LLMReasoningReport,
    VerificationIssue,
)
from agents.doc_verify.steps.decision import summarize_issue_counts
from config import PlatformSettings
from infrastructure.security import (
    DEFAULT_EXTERNAL_NOTICE,
    mask_pii,
    scrub_authenticity_claims,
    wrap_untrusted_payload,
)
from orchestration.lifecycle import ReasoningRunResult, run_conditional_reasoning


def build_fallback_report(
    discrepancies: list[AmbiguousDiscrepancy], *, reason: str = "deterministic_only_mode"
) -> LLMReasoningReport:
    """Build a deterministic fallback report flagging ambiguous discrepancies for human review."""
    assessments = [
        LLMDiscrepancyAssessment(
            discrepancy_id=d.discrepancy_id,
            likely_explanation=(
                f"Deterministic fallback ({reason}): ambiguous {d.category.lower()} variance on "
                f"'{d.field_name}' between '{d.left_value}' and '{d.right_value}'."
                + (f" Hint: {d.deterministic_hint}" if d.deterministic_hint else "")
            ),
            risk_assessment=IssueSeverity.MEDIUM,
            recommend_human_review=True,
            suggested_verification_step=(
                f"Manually inspect ({', '.join(d.document_ids[:4])}) to resolve '{d.field_name}'."
            ),
            confidence=0.5,
        )
        for d in discrepancies
    ]
    return LLMReasoningReport(
        executive_summary=(
            f"Deterministic fallback flagged {len(discrepancies)} ambiguous discrepancy(ies) "
            "for human review. No deterministic validation failures were modified."
            if discrepancies
            else "No ambiguous discrepancies required LLM reasoning."
        ),
        discrepancy_assessments=assessments,
        recommended_next_steps=(
            ["Resolve flagged human-in-the-loop review items before approval."]
            if discrepancies
            else ["Proceed per deterministic decision outcome."]
        ),
        disclaimers=[DEFAULT_EXTERNAL_NOTICE],
    )


def sanitize_llm_report(
    report: LLMReasoningReport, external_flags: ExternalVerificationFlags
) -> tuple[LLMReasoningReport, list[str]]:
    """Scrub unverified external authenticity claims and attach required disclaimers."""
    ext_enabled = external_flags.any_enabled()
    warnings: list[str] = []

    safe_exec, changed = scrub_authenticity_claims(
        report.executive_summary, external_apis_enabled=ext_enabled
    )
    if changed:
        warnings.append("executive_summary scrubbed for unverified authenticity claim")

    safe_assessments = []
    for item in report.discrepancy_assessments:
        exp, c1 = scrub_authenticity_claims(
            item.likely_explanation, external_apis_enabled=ext_enabled
        )
        step, c2 = scrub_authenticity_claims(
            item.suggested_verification_step, external_apis_enabled=ext_enabled
        )
        if c1 or c2:
            warnings.append(f"discrepancy {item.discrepancy_id} scrubbed")
        safe_assessments.append(
            item.model_copy(update={"likely_explanation": exp, "suggested_verification_step": step})
        )

    safe_notes = [
        scrub_authenticity_claims(n, external_apis_enabled=ext_enabled)[0]
        for n in report.uncertain_classification_notes
    ]
    safe_obs = [
        scrub_authenticity_claims(o, external_apis_enabled=ext_enabled)[0]
        for o in report.additional_risk_observations
    ]
    disclaimers = list(report.disclaimers or [])
    if not ext_enabled and not any(
        "not been verified" in d.lower() or "external" in d.lower() for d in disclaimers
    ):
        disclaimers.append(DEFAULT_EXTERNAL_NOTICE)

    return (
        report.model_copy(
            update={
                "executive_summary": safe_exec,
                "discrepancy_assessments": safe_assessments,
                "uncertain_classification_notes": safe_notes,
                "additional_risk_observations": safe_obs,
                "disclaimers": disclaimers,
            }
        ),
        warnings,
    )


async def run_discrepancy_reasoning(
    *,
    settings: PlatformSettings,
    agent_builder: Callable[[PlatformSettings, Any], Any],
    application_id: str,
    discrepancies: list[AmbiguousDiscrepancy],
    deterministic_issues: list[VerificationIssue],
    external_flags: ExternalVerificationFlags,
) -> tuple[ReasoningRunResult[LLMReasoningReport], list[str]]:
    """Invoke the Agno reasoning agent for ambiguous discrepancies and sanitize its report."""
    payload = {
        "application_id": application_id,
        "locked_deterministic_issue_counts": summarize_issue_counts(deterministic_issues),
        "ambiguous_discrepancies": [
            json.loads(mask_pii(d.model_dump_json())) for d in discrepancies
        ],
    }
    prompt = (
        "Analyze ONLY the ambiguous discrepancies below. Do NOT override deterministic "
        "failures, modify source values, or claim official government verification.\n\n"
        f"{wrap_untrusted_payload(payload)}"
    )
    reasoning = await run_conditional_reasoning(
        settings=settings,
        agent_builder=agent_builder,
        prompt=prompt,
        schema_cls=LLMReasoningReport,
        fallback_factory=lambda reason: build_fallback_report(discrepancies, reason=reason),
        context_label=application_id,
        failure_prefix="llm_runtime_fallback",
    )
    safe_report, warnings = sanitize_llm_report(reasoning.report, external_flags)
    return (
        ReasoningRunResult(
            report=safe_report,
            provider=reasoning.provider,
            model=reasoning.model,
            fallback_used=reasoning.fallback_used,
            fallback_reason=reasoning.fallback_reason,
            tokens_in=reasoning.tokens_in,
            tokens_out=reasoning.tokens_out,
        ),
        warnings,
    )
