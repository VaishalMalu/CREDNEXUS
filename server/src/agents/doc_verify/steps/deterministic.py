"""Stage 2 (Deterministic Processing): quality, completeness, format, and cross-doc checks."""

from __future__ import annotations

from dataclasses import dataclass, field

from agents.doc_verify.schemas import (
    AmbiguousDiscrepancy,
    ApplicationContext,
    CompletenessSummary,
    CrossDocumentCheck,
    DocumentVerificationSummary,
    HumanReviewItem,
    ValidationRuleSet,
    VerificationIssue,
)
from agents.doc_verify.steps.completeness import run_completeness_checks
from agents.doc_verify.steps.cross_document import run_cross_document_validation
from agents.doc_verify.steps.format_validation import (
    validate_aadhaar_value,
    validate_document_dates_and_amounts,
    validate_gstin_value,
    validate_ifsc_value,
    validate_pan_value,
    validate_udyam_value,
)
from agents.doc_verify.steps.quality_checks import canonical_doc_type, run_quality_checks


@dataclass
class DeterministicValidationOutput:
    """Structured output produced by Stage 2 before conditional LLM reasoning."""

    issues: list[VerificationIssue] = field(default_factory=list)
    locked_issues: list[VerificationIssue] = field(default_factory=list)
    review_items: list[HumanReviewItem] = field(default_factory=list)
    doc_summaries: dict[str, DocumentVerificationSummary] = field(default_factory=dict)
    completeness: CompletenessSummary | None = None
    cross_checks: list[CrossDocumentCheck] = field(default_factory=list)
    ambiguous: list[AmbiguousDiscrepancy] = field(default_factory=list)


def _validate_borrower_identifiers(
    context: ApplicationContext, counter: list[int]
) -> list[VerificationIssue]:
    """Validate structured borrower-level identifiers (PAN, GSTIN, IFSC, Udyam)."""
    issues: list[VerificationIssue] = []
    b = context.borrower
    if b.pan_number:
        issues.extend(validate_pan_value(b.pan_number, document_id=None, counter=counter))
    if b.gstin:
        issues.extend(
            validate_gstin_value(
                b.gstin, document_id=None, counter=counter, expected_pan=b.pan_number
            )
        )
    if b.ifsc_code:
        issues.extend(validate_ifsc_value(b.ifsc_code, document_id=None, counter=counter))
    if b.udyam_number:
        issues.extend(validate_udyam_value(b.udyam_number, document_id=None, counter=counter))
    return issues


def _validate_document_formats(
    context: ApplicationContext, rules: ValidationRuleSet, counter: list[int]
) -> list[VerificationIssue]:
    """Validate per-document identifiers, dates, and financial amounts."""
    issues: list[VerificationIssue] = []
    expected_pan = context.borrower.pan_number
    for doc in context.documents:
        canon = canonical_doc_type(doc.doc_type)
        fmap = doc.get_field_map()
        if canon == "PAN" or "pan_number" in fmap:
            issues.extend(
                validate_pan_value(
                    fmap.get("pan_number"),
                    document_id=doc.document_id,
                    counter=counter,
                    allow_masked=(canon == "ITR"),
                )
            )
        if canon in ("GST_REGISTRATION", "GST_RETURN") or "gstin" in fmap:
            issues.extend(
                validate_gstin_value(
                    fmap.get("gstin"),
                    document_id=doc.document_id,
                    counter=counter,
                    expected_pan=expected_pan,
                )
            )
        if canon == "BANK_STATEMENT" or "ifsc_code" in fmap:
            issues.extend(
                validate_ifsc_value(
                    fmap.get("ifsc_code"), document_id=doc.document_id, counter=counter
                )
            )
        if canon == "UDYAM_CERT" or "udyam_number" in fmap:
            issues.extend(
                validate_udyam_value(
                    fmap.get("udyam_number"), document_id=doc.document_id, counter=counter
                )
            )
        if canon == "AADHAAR" or "aadhaar_masked" in fmap:
            issues.extend(
                validate_aadhaar_value(
                    fmap.get("aadhaar_masked"), document_id=doc.document_id, counter=counter
                )
            )
        issues.extend(
            validate_document_dates_and_amounts(
                document_id=doc.document_id,
                doc_type=canon,
                fields=fmap,
                rules=rules,
                counter=counter,
            )
        )
    return issues


def run_deterministic_validation(
    context: ApplicationContext, rules: ValidationRuleSet, counter: list[int]
) -> DeterministicValidationOutput:
    """Execute all deterministic quality, completeness, format, and cross-document checks."""
    ctx = context.model_copy(deep=True)
    issues: list[VerificationIssue] = []
    review_items: list[HumanReviewItem] = []

    q_issues, q_reviews, doc_summaries = run_quality_checks(ctx.documents, rules, counter)
    issues.extend(q_issues)
    review_items.extend(q_reviews)

    completeness, c_issues = run_completeness_checks(ctx, rules, doc_summaries, counter)
    issues.extend(c_issues)

    issues.extend(_validate_borrower_identifiers(ctx, counter))
    issues.extend(_validate_document_formats(ctx, rules, counter))

    cross_checks, x_issues, ambiguous, x_reviews = run_cross_document_validation(
        ctx, rules, counter
    )
    issues.extend(x_issues)
    review_items.extend(x_reviews)

    return DeterministicValidationOutput(
        issues=issues,
        locked_issues=[i.model_copy(deep=True) for i in issues],
        review_items=review_items,
        doc_summaries=doc_summaries,
        completeness=completeness,
        cross_checks=cross_checks,
        ambiguous=ambiguous,
    )
