"""Required document category and mandatory field completeness checks."""

from __future__ import annotations

from agents.doc_verify.schemas.input import ApplicationContext, DocumentRecord
from agents.doc_verify.schemas.output import (
    CompletenessSummary,
    DocumentVerificationSummary,
    VerificationIssue,
)
from agents.doc_verify.schemas.rules import (
    IssueSeverity,
    RequiredDocumentSpec,
    ValidationRuleSet,
)
from agents.doc_verify.validators.quality_validators import canonical_doc_type


def _normalize_constitution_key(constitution: str | None) -> str:
    lower = (constitution or "proprietorship").strip().lower()
    if "proprietor" in lower:
        return "proprietorship"
    if "partner" in lower and "llp" not in lower:
        return "partnership"
    if "llp" in lower:
        return "llp"
    if "private" in lower or "public" in lower or "ltd" in lower or "company" in lower:
        return "private_limited"
    return "proprietorship"


def _doc_matches_spec(doc: DocumentRecord, spec: RequiredDocumentSpec) -> bool:
    if doc.processing_status.upper() == "MISSING":
        return False
    tokens = {canonical_doc_type(doc.doc_type), doc.doc_type.upper()}
    if doc.detected_doc_type:
        tokens.add(canonical_doc_type(doc.detected_doc_type))
    aliases = {canonical_doc_type(a) for a in spec.aliases} | {a.upper() for a in spec.aliases}
    if tokens & aliases:
        return True
    fname = (doc.file_name or "").upper()
    return any(alias.replace("_", "") in fname.replace("_", "").replace("-", "") for alias in spec.aliases)


def _make_issue(
    counter: list[int],
    *,
    rule_id: str,
    category: str,
    severity: IssueSeverity,
    message: str,
    document_id: str | None = None,
    field_name: str | None = None,
    expected_value: str | None = None,
    observed_value: str | None = None,
    requires_human_review: bool = False,
    recommended_action: str = "",
) -> VerificationIssue:
    counter[0] += 1
    return VerificationIssue(
        issue_id=f"ISS_{counter[0]:04d}",
        rule_id=rule_id,
        category=category,
        severity=severity,
        document_id=document_id,
        field_name=field_name,
        expected_value=expected_value,
        observed_value=observed_value,
        message=message,
        is_deterministic=True,
        requires_human_review=requires_human_review,
        recommended_action=recommended_action,
    )


def run_completeness_checks(
    context: ApplicationContext,
    rules: ValidationRuleSet,
    summaries: dict[str, DocumentVerificationSummary],
    counter: list[int],
) -> tuple[CompletenessSummary, list[VerificationIssue]]:
    """Verify required document categories and mandatory fields per document."""
    issues: list[VerificationIssue] = []
    borrower = context.borrower
    const_key = _normalize_constitution_key(borrower.constitution)
    turnover = float(borrower.annual_turnover_ttm_inr or 0.0)
    is_high_turnover = turnover > rules.financial_tolerances.high_turnover_threshold_inr

    required_specs: list[RequiredDocumentSpec] = list(rules.required_documents.universal)
    required_specs.extend(rules.required_documents.by_constitution.get(const_key, []))
    if is_high_turnover:
        required_specs.extend(rules.required_documents.high_turnover)

    present_categories: list[str] = []
    missing_categories: list[str] = []
    blocking_missing: list[str] = []

    for spec in required_specs:
        found = any(_doc_matches_spec(doc, spec) for doc in context.documents)
        # Also honor structured upstream records already verified in Supabase
        if not found and spec.category == "PAN" and (borrower.pan_number or borrower.pan_masked):
            found = True
        if not found and spec.category == "ITR" and context.existing_itr_records:
            found = True
        if not found and spec.category == "FINANCIAL_STATEMENTS" and context.existing_financial_statements:
            found = True
        if not found and spec.category == "BUSINESS_REGISTRATION" and (borrower.gstin or borrower.udyam_number):
            found = True

        if found:
            present_categories.append(spec.category)
        else:
            missing_categories.append(spec.category)
            if spec.blocks_financial_analysis:
                blocking_missing.append(spec.category)
            issues.append(
                _make_issue(
                    counter,
                    rule_id=f"REQ_DOC_MISSING_{spec.category}",
                    category="COMPLETENESS",
                    severity=spec.severity_if_missing,
                    field_name=spec.category,
                    expected_value="Present",
                    observed_value="Missing",
                    message=f"Required document category '{spec.category}' is missing ({spec.description}).",
                    requires_human_review=spec.severity_if_missing in (IssueSeverity.HIGH, IssueSeverity.CRITICAL),
                    recommended_action=f"Request borrower to upload: {spec.description}.",
                )
            )

    # Mandatory fields check per extracted document
    for doc in context.documents:
        canon = canonical_doc_type(doc.doc_type)
        required_fields = rules.mandatory_fields.get(canon, [])
        if not required_fields:
            continue
        fmap = doc.get_field_map()
        missing_fields: list[str] = []
        for req_field in required_fields:
            val = fmap.get(req_field.lower())
            if val is None or (isinstance(val, str) and not val.strip()):
                missing_fields.append(req_field)

        if missing_fields:
            if doc.document_id in summaries:
                summaries[doc.document_id].missing_mandatory_fields = missing_fields
            sev = IssueSeverity.HIGH if len(missing_fields) >= 2 else IssueSeverity.MEDIUM
            issues.append(
                _make_issue(
                    counter,
                    rule_id="REQ_MANDATORY_FIELDS_MISSING",
                    category="MANDATORY_FIELDS",
                    severity=sev,
                    document_id=doc.document_id,
                    field_name=",".join(missing_fields),
                    expected_value=", ".join(required_fields),
                    observed_value=f"missing: {', '.join(missing_fields)}",
                    message=f"Document '{canon}' is missing mandatory field(s): {', '.join(missing_fields)}.",
                    requires_human_review=True,
                    recommended_action="Check OCR extraction or request a clearer copy of the document.",
                )
            )

    total_req = len(required_specs)
    pct = round((len(present_categories) / total_req) * 100.0, 2) if total_req else 100.0
    summary = CompletenessSummary(
        constitution=borrower.constitution,
        turnover_bracket="GT_7_5_CR" if is_high_turnover else "LE_7_5_CR",
        total_required_categories=total_req,
        present_categories=present_categories,
        missing_categories=missing_categories,
        blocking_missing_categories=blocking_missing,
        completeness_pct=pct,
    )
    return summary, issues
