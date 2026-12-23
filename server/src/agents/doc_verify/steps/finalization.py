"""Stage 4 (Finalization): immutability, deterministic lock, decision, readiness, and audit."""

from __future__ import annotations

import time
from typing import Any

from agents.doc_verify.schemas import (
    SEVERITY_RANK,
    AmbiguousDiscrepancy,
    ApplicationContext,
    CompletenessSummary,
    CrossDocumentCheck,
    DocumentVerificationSummary,
    HumanReviewItem,
    LLMReasoningReport,
    ValidationRuleSet,
    VerificationIssue,
    VerificationResult,
)
from agents.doc_verify.steps.decision import (
    compute_decision,
    compute_overall_confidence,
    evaluate_financial_analysis_readiness,
    summarize_issue_counts,
    update_document_summaries,
)
from infrastructure.audit import AuditEvent, build_audit_event
from infrastructure.exceptions import DeterministicLockViolationError
from infrastructure.security import DEFAULT_EXTERNAL_NOTICE, verify_source_immutability
from orchestration.lifecycle import ReasoningRunResult


def enforce_deterministic_lock(
    before_issues: list[VerificationIssue], after_issues: list[VerificationIssue]
) -> None:
    """Verify no deterministic issue was dropped, downgraded, or mutated after LLM reasoning."""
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
                f"Deterministic issue {issue_id} severity downgraded from "
                f"{orig.severity.value} to {curr.severity.value}."
            )
        if curr.rule_id != orig.rule_id or curr.document_id != orig.document_id:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} metadata was mutated."
            )


def attach_advisory_llm_notes(
    issues: list[VerificationIssue],
    ambiguous: list[AmbiguousDiscrepancy],
    llm_report: LLMReasoningReport | None,
) -> None:
    """Attach advisory-only LLM explanations to matching issues without altering severity."""
    if not llm_report or not llm_report.discrepancy_assessments:
        return
    assessment_map = {a.discrepancy_id: a for a in llm_report.discrepancy_assessments}
    discrepancy_map = {d.field_name: d.discrepancy_id for d in ambiguous}
    for iss in issues:
        did = discrepancy_map.get(iss.field_name or "")
        if did and did in assessment_map:
            assessment = assessment_map[did]
            iss.llm_analysis = (
                f"[Advisory only — {assessment.risk_assessment.value}] "
                f"{assessment.likely_explanation}"
            )


def finalize_verification_result(
    *,
    verification_id: str,
    idempotency_key: str,
    context: ApplicationContext,
    rules: ValidationRuleSet,
    source_snapshot_hash: str,
    started_at: float,
    locked_issues: list[VerificationIssue],
    issues: list[VerificationIssue],
    review_items: list[HumanReviewItem],
    doc_summaries: dict[str, DocumentVerificationSummary],
    completeness: CompletenessSummary,
    cross_checks: list[CrossDocumentCheck],
    ambiguous: list[AmbiguousDiscrepancy],
    prompt_injection_flags: list[str],
    reasoning: ReasoningRunResult[LLMReasoningReport] | None,
) -> VerificationResult:
    """Verify locks, compute deterministic decision & readiness handoff, and build final result."""
    verify_source_immutability(source_snapshot_hash, context.model_dump(mode="json"))
    enforce_deterministic_lock(locked_issues, issues)

    llm_report = reasoning.report if reasoning else None
    attach_advisory_llm_notes(issues, ambiguous, llm_report)

    updated_doc_summaries = update_document_summaries(doc_summaries, issues)
    decision = compute_decision(
        issues=issues, review_items=review_items, ambiguous=ambiguous, rules=rules
    )
    handoff = evaluate_financial_analysis_readiness(
        application_id=context.application_id,
        borrower_id=context.borrower.borrower_id,
        verification_id=verification_id,
        decision=decision,
        completeness=completeness,
        issues=issues,
        document_summaries=updated_doc_summaries,
        rules=rules,
    )
    notice = (
        "Authorized external verification flags are enabled for configured providers."
        if rules.external_verification.any_enabled()
        else DEFAULT_EXTERNAL_NOTICE
    )
    return VerificationResult(
        verification_id=verification_id,
        application_id=context.application_id,
        borrower_id=context.borrower.borrower_id,
        idempotency_key=idempotency_key,
        ruleset_version=rules.ruleset_version,
        decision=decision,
        financial_analysis_ready=handoff.ready,
        readiness_reason=handoff.readiness_reason,
        overall_confidence=compute_overall_confidence(updated_doc_summaries, completeness),
        total_documents=len(updated_doc_summaries),
        valid_documents=sum(1 for s in updated_doc_summaries if s.status.value == "PASS"),
        issue_counts=summarize_issue_counts(issues),
        document_summaries=updated_doc_summaries,
        completeness_summary=completeness,
        issues=issues,
        cross_document_checks=cross_checks,
        ambiguous_discrepancies=ambiguous,
        human_review_items=review_items,
        llm_reasoning=llm_report,
        handoff_payload=handoff,
        external_verification_notice=notice,
        prompt_injection_flags=sorted(set(prompt_injection_flags)),
        source_snapshot_hash=source_snapshot_hash,
        deterministic_lock_verified=True,
        llm_provider=reasoning.provider if reasoning else None,
        llm_model=reasoning.model if reasoning else None,
        llm_fallback_used=reasoning.fallback_used if reasoning else False,
        llm_fallback_reason=reasoning.fallback_reason if reasoning else None,
        duration_ms=int((time.perf_counter() - started_at) * 1000),
    )


async def log_verification_audit(
    store: Any,
    *,
    application_id: str,
    action: str,
    actor_type: str = "AGENT",
    actor_id: str = "doc_verify",
    borrower_id: str | None = None,
    verification_id: str | None = None,
    entity_ref: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append a hash-chained, PII-masked audit event for `doc_verify` lifecycle transitions."""
    prev = await store.get_latest_audit_hash(application_id)
    event = build_audit_event(
        application_id=application_id,
        borrower_id=borrower_id,
        verification_id=verification_id,
        action=action,
        actor_type=actor_type,
        actor_id=actor_id,
        entity_ref=entity_ref,
        details=details,
        prev_event_hash=prev,
    )
    await store.append_audit_event(event)
    return event
