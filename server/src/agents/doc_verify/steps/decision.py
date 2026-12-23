"""Shared issue factory, deterministic decision matrix, and financial readiness gate."""

from __future__ import annotations

from agents.doc_verify.schemas import (
    SEVERITY_RANK,
    AmbiguousDiscrepancy,
    CheckStatus,
    CompletenessSummary,
    DocumentVerificationSummary,
    FinancialAnalysisHandoff,
    HumanReviewItem,
    IssueSeverity,
    ValidationRuleSet,
    VerificationDecision,
    VerificationIssue,
)


def make_verification_issue(
    counter: list[int],
    *,
    rule_id: str,
    category: str,
    severity: IssueSeverity,
    message: str,
    document_id: str | None = None,
    related_document_ids: list[str] | None = None,
    field_name: str | None = None,
    expected_value: str | None = None,
    observed_value: str | None = None,
    requires_human_review: bool = False,
    recommended_action: str = "",
) -> VerificationIssue:
    """Create a deterministically numbered `VerificationIssue`."""
    counter[0] += 1
    return VerificationIssue(
        issue_id=f"ISS_{counter[0]:04d}",
        rule_id=rule_id,
        category=category,
        severity=severity,
        document_id=document_id,
        related_document_ids=related_document_ids or [],
        field_name=field_name,
        expected_value=expected_value,
        observed_value=observed_value,
        message=message,
        is_deterministic=True,
        requires_human_review=requires_human_review,
        recommended_action=recommended_action,
    )


def summarize_issue_counts(issues: list[VerificationIssue]) -> dict[str, int]:
    counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for issue in issues:
        counts[issue.severity.value] = counts.get(issue.severity.value, 0) + 1
    return counts


def update_document_summaries(
    summaries: dict[str, DocumentVerificationSummary],
    issues: list[VerificationIssue],
) -> list[DocumentVerificationSummary]:
    """Roll up issue counts, highest severity, and status into each DocumentVerificationSummary."""
    issues_by_doc: dict[str, list[VerificationIssue]] = {doc_id: [] for doc_id in summaries}
    for issue in issues:
        if issue.document_id and issue.document_id in issues_by_doc:
            issues_by_doc[issue.document_id].append(issue)

    updated: list[DocumentVerificationSummary] = []
    for doc_id, summary in summaries.items():
        doc_issues = issues_by_doc.get(doc_id, [])
        highest: IssueSeverity | None = None
        for iss in doc_issues:
            if highest is None or SEVERITY_RANK[iss.severity] > SEVERITY_RANK[highest]:
                highest = iss.severity

        if highest == IssueSeverity.CRITICAL:
            status = CheckStatus.FAIL
        elif highest == IssueSeverity.HIGH:
            status = CheckStatus.FAIL if summary.classification_status == "MISMATCH" else CheckStatus.WARNING
        elif highest in (IssueSeverity.MEDIUM, IssueSeverity.LOW):
            status = CheckStatus.WARNING
        else:
            status = CheckStatus.PASS

        updated.append(
            summary.model_copy(
                update={
                    "issue_count": len(doc_issues),
                    "highest_severity": highest,
                    "status": status,
                }
            )
        )
    return updated


def compute_overall_confidence(
    summaries: list[DocumentVerificationSummary],
    completeness: CompletenessSummary,
) -> float:
    ocr_scores = [s.ocr_confidence for s in summaries if s.ocr_confidence is not None]
    avg_ocr = sum(ocr_scores) / len(ocr_scores) if ocr_scores else 0.5
    comp_score = completeness.completeness_pct / 100.0
    blended = (0.65 * avg_ocr) + (0.35 * comp_score)
    return round(max(0.0, min(1.0, blended)), 4)


def compute_decision(
    *,
    issues: list[VerificationIssue],
    review_items: list[HumanReviewItem],
    ambiguous: list[AmbiguousDiscrepancy],
    rules: ValidationRuleSet,
) -> VerificationDecision:
    """Strictly deterministic decision matrix: PASS | MANUAL_REVIEW | FAIL."""
    counts = summarize_issue_counts(issues)
    policy = rules.decision_policy

    if policy.fail_on_any_critical and counts["CRITICAL"] > 0:
        return VerificationDecision.FAIL
    if counts["HIGH"] >= policy.fail_on_high_count_at_least:
        return VerificationDecision.FAIL
    if policy.manual_review_on_any_high and counts["HIGH"] > 0:
        return VerificationDecision.MANUAL_REVIEW
    if counts["MEDIUM"] >= policy.manual_review_on_medium_count_at_least:
        return VerificationDecision.MANUAL_REVIEW
    if policy.manual_review_on_uncertain_fields and any(
        r.review_status == "PENDING_REVIEW" for r in review_items
    ):
        return VerificationDecision.MANUAL_REVIEW
    if policy.manual_review_on_ambiguous_discrepancies and ambiguous:
        return VerificationDecision.MANUAL_REVIEW
    return VerificationDecision.PASS


def evaluate_financial_analysis_readiness(
    *,
    application_id: str,
    borrower_id: str,
    verification_id: str,
    decision: VerificationDecision,
    completeness: CompletenessSummary,
    issues: list[VerificationIssue],
    document_summaries: list[DocumentVerificationSummary],
    rules: ValidationRuleSet,
) -> FinancialAnalysisHandoff:
    """Determine whether the application is ready for the downstream Financial Analysis Agent."""
    req_cfg = rules.financial_analysis_requirements
    present_set = set(completeness.present_categories)
    avail_fin = [c for c in req_cfg.required_categories if c in present_set]
    missing_fin = [c for c in req_cfg.required_categories if c not in present_set]

    blocking_issues = [
        i.issue_id for i in issues if i.severity == IssueSeverity.CRITICAL
    ]
    reasons: list[str] = []
    ready = True

    if req_cfg.block_on_fail_decision and decision == VerificationDecision.FAIL:
        ready = False
        reasons.append("Verification decision is FAIL.")
    if req_cfg.block_on_critical_issues and blocking_issues:
        ready = False
        reasons.append(f"{len(blocking_issues)} CRITICAL issue(s) block financial analysis.")
    if decision == VerificationDecision.MANUAL_REVIEW and not req_cfg.allow_manual_review_if_non_blocking:
        ready = False
        reasons.append("Manual human review is required before financial analysis.")
    if completeness.blocking_missing_categories:
        ready = False
        reasons.append(
            f"Missing blocking document categories: {', '.join(completeness.blocking_missing_categories)}."
        )
    if len(avail_fin) < req_cfg.min_required_present:
        ready = False
        reasons.append(
            f"Only {len(avail_fin)}/{req_cfg.min_required_present} required financial document categories present."
        )

    caveats: list[str] = []
    if decision == VerificationDecision.MANUAL_REVIEW:
        caveats.append("Pending human-in-the-loop review items exist.")
    for iss in issues:
        if iss.severity in (IssueSeverity.MEDIUM, IssueSeverity.HIGH) and len(caveats) < 8:
            caveats.append(f"[{iss.severity.value}] {iss.rule_id}: {iss.message}")

    from agents.doc_verify.steps.quality_checks import canonical_doc_type

    verified_doc_ids = [
        s.document_id
        for s in document_summaries
        if s.status != CheckStatus.FAIL and not s.is_duplicate
        and canonical_doc_type(s.declared_doc_type) != "UNKNOWN"
    ]

    if ready:
        readiness_reason = (
            "All required financial documents passed verification without blocking issues; "
            "application is ready for the Financial Analysis Agent."
        )
    else:
        readiness_reason = " ".join(reasons)

    return FinancialAnalysisHandoff(
        ready=ready,
        readiness_reason=readiness_reason,
        application_id=application_id,
        borrower_id=borrower_id,
        verification_id=verification_id,
        verification_decision=decision,
        available_financial_categories=avail_fin,
        missing_financial_categories=missing_fin,
        blocking_issue_ids=blocking_issues,
        caveats=caveats,
        verified_document_ids=verified_doc_ids,
    )
