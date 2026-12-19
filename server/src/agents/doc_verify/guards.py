"""Document-verification-specific output lock & LLM report sanitizer."""

from __future__ import annotations

from agents.doc_verify.schemas.output import LLMReasoningReport, VerificationIssue
from agents.doc_verify.schemas.rules import SEVERITY_RANK, ExternalVerificationFlags
from shared.exceptions import DeterministicLockViolationError
from shared.security.output_guard import (
    DEFAULT_EXTERNAL_NOTICE,
    scrub_authenticity_claims,
)


def sanitize_llm_report(
    report: LLMReasoningReport,
    external_flags: ExternalVerificationFlags,
) -> tuple[LLMReasoningReport, list[str]]:
    """Enforce non-authenticity-claim rules across every field of LLMReasoningReport."""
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
            warnings.append(
                f"discrepancy {item.discrepancy_id} scrubbed for unverified authenticity claim"
            )
        safe_assessments.append(
            item.model_copy(
                update={"likely_explanation": exp, "suggested_verification_step": step}
            )
        )

    safe_notes = []
    for note in report.uncertain_classification_notes:
        cleaned, c = scrub_authenticity_claims(note, external_apis_enabled=ext_enabled)
        if c:
            warnings.append("classification note scrubbed for unverified authenticity claim")
        safe_notes.append(cleaned)

    safe_obs = []
    for obs in report.additional_risk_observations:
        cleaned, c = scrub_authenticity_claims(obs, external_apis_enabled=ext_enabled)
        if c:
            warnings.append("risk observation scrubbed for unverified authenticity claim")
        safe_obs.append(cleaned)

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


def enforce_deterministic_lock(
    before_issues: list[VerificationIssue],
    after_issues: list[VerificationIssue],
) -> None:
    """Verify no deterministic issue was removed, downgraded, or altered."""
    det_before = {i.issue_id: i for i in before_issues if i.is_deterministic}
    det_after = {i.issue_id: i for i in after_issues if i.is_deterministic}

    for issue_id, orig in det_before.items():
        if issue_id not in det_after:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} was dropped during reasoning stage."
            )
        curr = det_after[issue_id]
        if SEVERITY_RANK[curr.severity] < SEVERITY_RANK[orig.severity]:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} severity was downgraded from "
                f"{orig.severity.value} to {curr.severity.value}."
            )
        if curr.rule_id != orig.rule_id or curr.document_id != orig.document_id:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} metadata was mutated."
            )
