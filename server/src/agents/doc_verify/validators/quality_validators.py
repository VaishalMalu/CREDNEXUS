"""Quality validators: missing pages, duplicates, OCR confidence, classification."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from typing import Any

from agents.doc_verify.schemas.input import DocumentRecord
from agents.doc_verify.schemas.output import (
    CheckStatus,
    DocumentVerificationSummary,
    HumanReviewItem,
    VerificationIssue,
)
from agents.doc_verify.schemas.rules import IssueSeverity, ValidationRuleSet

CLASSIFICATION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "PAN": ("permanent account number", "income tax department", "govt. of india"),
    "AADHAAR": ("unique identification authority", "aadhaar", "uidai", "mera aadhaar"),
    "GST_REGISTRATION": (
        "certificate of registration",
        "goods and services tax",
        "gstin",
        "principal place of business",
    ),
    "GST_RETURN": ("gstr-1", "gstr-3b", "gstr-2b", "taxable value", "cgst", "sgst", "igst"),
    "UDYAM_CERT": ("udyam registration certificate", "udyam-", "ministry of micro, small"),
    "BANK_STATEMENT": (
        "statement of account",
        "opening balance",
        "closing balance",
        "ifsc",
        "debit",
        "credit",
    ),
    "ITR": ("indian income tax return", "assessment year", "gross total income", "acknowledgement"),
    "BALANCE_SHEET": ("balance sheet", "total assets", "total liabilities", "shareholders funds"),
    "PROFIT_AND_LOSS": ("profit and loss", "revenue from operations", "net profit", "expenditure"),
    "PROPRIETORSHIP_DECLARATION": ("sole proprietorship", "proprietorship declaration"),
    "PARTNERSHIP_DEED": ("partnership deed", "partners", "profit sharing ratio"),
    "LLP_AGREEMENT": ("llp agreement", "limited liability partnership"),
    "MOA_AOA": ("memorandum of association", "articles of association", "certificate of incorporation"),
    "BOARD_RESOLUTION": ("board resolution", "certified true copy", "resolved that"),
}

_PAGE_OF_TOTAL_RE = re.compile(r"\bpage\s+(\d+)\s+of\s+(\d+)\b", re.I)

_DOC_TYPE_SYNONYMS: dict[str, str] = {
    "PAN_CARD": "PAN",
    "COMPANY_PAN": "PAN",
    "PROMOTER_PAN": "PAN",
    "AADHAAR_CARD": "AADHAAR",
    "GST_CERT": "GST_REGISTRATION",
    "GST": "GST_REGISTRATION",
    "GSTR1": "GST_RETURN",
    "GSTR3B": "GST_RETURN",
    "UDYAM": "UDYAM_CERT",
    "BANK": "BANK_STATEMENT",
    "STATEMENT_OF_ACCOUNT": "BANK_STATEMENT",
    "INCOME_TAX_RETURN": "ITR",
    "ITR_ACK": "ITR",
    "FINANCIALS": "FINANCIAL_STATEMENTS",
    "AUDITED_FS": "FINANCIAL_STATEMENTS",
    "PROPRIETORSHIP_DECL": "PROPRIETORSHIP_DECLARATION",
}


def canonical_doc_type(doc_type: str | None) -> str:
    if not doc_type:
        return "UNKNOWN"
    norm = re.sub(r"[\s\-]+", "_", doc_type.strip().upper())
    return _DOC_TYPE_SYNONYMS.get(norm, norm)


def infer_classification_from_text(text: str | None) -> tuple[str | None, float | None, list[str]]:
    """Lightweight evidence-based classification cross-check from OCR text preview."""
    if not text or not text.strip():
        return None, None, []
    lower = text.lower()
    scores: dict[str, list[str]] = {}
    for doc_type, kws in CLASSIFICATION_KEYWORDS.items():
        matched = [kw for kw in kws if kw in lower]
        if matched:
            scores[doc_type] = matched

    if re.search(r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b", text, re.I):
        scores.setdefault("UDYAM_CERT", []).append("regex:UDYAM")
    if re.search(r"\b[A-Z]{5}\d{4}[A-Z]\b", text):
        scores.setdefault("PAN", []).append("regex:PAN")

    if not scores:
        return "UNKNOWN", 0.0, []

    ranked = sorted(scores.items(), key=lambda kv: len(kv[1]), reverse=True)
    best_type, best_ev = ranked[0]
    total_kws = max(1, len(CLASSIFICATION_KEYWORDS.get(best_type, ())))
    conf = round(min(1.0, len(best_ev) / total_kws), 3)
    if len(ranked) > 1 and len(ranked[1][1]) == len(best_ev):
        return f"AMBIGUOUS:{best_type}|{ranked[1][0]}", conf, best_ev
    return best_type, conf, best_ev


def _doc_field_fingerprint(doc: DocumentRecord) -> str | None:
    fields = doc.get_field_map()
    key_subset = {}
    for k in (
        "pan_number",
        "gstin",
        "udyam_number",
        "account_number_masked",
        "ifsc_code",
        "assessment_year",
        "tax_period",
        "reporting_period",
        "statement_period",
        "gross_receipts",
        "opening_balance",
        "closing_balance",
    ):
        val = fields.get(k)
        if val not in (None, ""):
            key_subset[k] = str(val).strip().upper()
    if len(key_subset) < 2:
        return None
    canonical = json.dumps(
        {"doc_type": canonical_doc_type(doc.doc_type), "fields": key_subset},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _make_issue(
    counter: list[int],
    *,
    rule_id: str,
    category: str,
    severity: IssueSeverity,
    document_id: str,
    message: str,
    field_name: str | None = None,
    expected_value: str | None = None,
    observed_value: str | None = None,
    related_document_ids: list[str] | None = None,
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
        related_document_ids=related_document_ids or [],
        field_name=field_name,
        expected_value=expected_value,
        observed_value=observed_value,
        message=message,
        is_deterministic=True,
        requires_human_review=requires_human_review,
        recommended_action=recommended_action,
    )


def _make_review_item(
    *,
    application_id: str,
    document_id: str,
    field_name: str,
    extracted_value: Any,
    ocr_confidence: float | None,
    reason: str,
    severity: IssueSeverity,
    suggested_action: str,
) -> HumanReviewItem:
    return HumanReviewItem(
        review_id=f"REV_{uuid.uuid4().hex[:10].upper()}",
        application_id=application_id,
        document_id=document_id,
        field_name=field_name,
        extracted_value=str(extracted_value) if extracted_value is not None else None,
        ocr_confidence=ocr_confidence,
        reason=reason,
        severity=severity,
        suggested_action=suggested_action,
    )


def run_quality_checks(
    documents: list[DocumentRecord],
    rules: ValidationRuleSet,
    counter: list[int],
) -> tuple[list[VerificationIssue], list[HumanReviewItem], dict[str, DocumentVerificationSummary]]:
    """Run missing-page, duplicate, OCR confidence, and classification checks."""
    issues: list[VerificationIssue] = []
    review_items: list[HumanReviewItem] = []
    summaries: dict[str, DocumentVerificationSummary] = {}

    seen_sha256: dict[str, str] = {}
    seen_fingerprint: dict[str, str] = {}
    critical_fields = {f.lower() for f in rules.ocr_confidence.critical_fields}

    for doc in documents:
        declared = canonical_doc_type(doc.doc_type)
        detected_raw = doc.detected_doc_type
        detected_conf: float | None = None
        if not detected_raw and doc.raw_text_preview:
            detected_raw, detected_conf, _ = infer_classification_from_text(doc.raw_text_preview)

        classification_status = "UNVERIFIED"
        detected_canonical: str | None = None

        if detected_raw:
            if detected_raw.startswith("AMBIGUOUS:"):
                classification_status = "AMBIGUOUS"
                detected_canonical = detected_raw
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="CLS_AMBIGUOUS",
                        category="CLASSIFICATION",
                        severity=rules.classification.ambiguous_severity,
                        document_id=doc.document_id,
                        field_name="doc_type",
                        expected_value=declared,
                        observed_value=detected_raw,
                        message=f"Document classification is ambiguous ({detected_raw}).",
                        requires_human_review=True,
                        recommended_action="Officer must confirm the document category manually.",
                    )
                )
                review_items.append(
                    _make_review_item(
                        application_id=doc.application_id,
                        document_id=doc.document_id,
                        field_name="doc_type",
                        extracted_value=detected_raw,
                        ocr_confidence=detected_conf,
                        reason="Ambiguous document classification",
                        severity=rules.classification.ambiguous_severity,
                        suggested_action="Confirm true document type from uploaded PDF.",
                    )
                )
            else:
                detected_canonical = canonical_doc_type(detected_raw)
                if detected_canonical == "UNKNOWN":
                    classification_status = "UNSUPPORTED"
                    issues.append(
                        _make_issue(
                            counter,
                            rule_id="CLS_UNSUPPORTED",
                            category="CLASSIFICATION",
                            severity=rules.classification.unsupported_severity,
                            document_id=doc.document_id,
                            field_name="doc_type",
                            expected_value=declared,
                            observed_value="UNKNOWN",
                            message="OCR content did not match any supported MSME document category.",
                            requires_human_review=True,
                            recommended_action="Inspect uploaded file for relevance or readability.",
                        )
                    )
                elif (
                    declared != "UNKNOWN"
                    and detected_canonical != declared
                    and not (
                        declared == "FINANCIAL_STATEMENTS"
                        and detected_canonical in ("BALANCE_SHEET", "PROFIT_AND_LOSS")
                    )
                ):
                    classification_status = "MISMATCH"
                    issues.append(
                        _make_issue(
                            counter,
                            rule_id="CLS_TYPE_MISMATCH",
                            category="CLASSIFICATION",
                            severity=rules.classification.mismatch_severity,
                            document_id=doc.document_id,
                            field_name="doc_type",
                            expected_value=declared,
                            observed_value=detected_canonical,
                            message=(
                                f"Uploaded as '{declared}' but OCR content classifies as "
                                f"'{detected_canonical}'."
                            ),
                            requires_human_review=True,
                            recommended_action="Re-classify document or request the correct file.",
                        )
                    )
                    review_items.append(
                        _make_review_item(
                            application_id=doc.application_id,
                            document_id=doc.document_id,
                            field_name="doc_type",
                            extracted_value=f"declared={declared}, detected={detected_canonical}",
                            ocr_confidence=detected_conf or doc.ocr_confidence,
                            reason="Document classification mismatch",
                            severity=rules.classification.mismatch_severity,
                            suggested_action="Verify file contents and correct doc_type.",
                        )
                    )
                else:
                    classification_status = "MATCH"

        # Missing page checks
        missing_pages: list[int] = []
        observed_set = sorted(
            {p for p in doc.observed_pages if isinstance(p, int) and p >= 1}
            | {f.source_page for f in doc.extracted_fields if f.source_page and f.source_page >= 1}
        )
        expected_total = doc.page_count
        if doc.raw_text_preview:
            for m in _PAGE_OF_TOTAL_RE.finditer(doc.raw_text_preview):
                pg, tot = int(m.group(1)), int(m.group(2))
                if tot > 0:
                    expected_total = max(expected_total or 0, tot)
                if pg >= 1 and pg not in observed_set:
                    observed_set.append(pg)
            observed_set = sorted(set(observed_set))

        if rules.page_integrity.check_page_sequence and expected_total and observed_set:
            expected_range = set(range(1, expected_total + 1))
            missing_pages = sorted(expected_range - set(observed_set))
            if missing_pages:
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="QUAL_MISSING_PAGES",
                        category="PAGE_INTEGRITY",
                        severity=IssueSeverity.HIGH,
                        document_id=doc.document_id,
                        field_name="pages",
                        expected_value=f"pages 1..{expected_total}",
                        observed_value=f"missing {missing_pages}",
                        message=f"Detected missing page(s) {missing_pages} out of {expected_total} expected.",
                        requires_human_review=True,
                        recommended_action="Request complete document containing all pages.",
                    )
                )

        min_pages = rules.page_integrity.min_pages_by_type.get(declared)
        if min_pages and doc.page_count is not None and doc.page_count < min_pages:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="QUAL_INSUFFICIENT_PAGES",
                    category="PAGE_INTEGRITY",
                    severity=IssueSeverity.HIGH,
                    document_id=doc.document_id,
                    field_name="page_count",
                    expected_value=f">= {min_pages}",
                    observed_value=str(doc.page_count),
                    message=f"Document has fewer pages ({doc.page_count}) than minimum ({min_pages}).",
                    recommended_action="Request complete multi-page document.",
                )
            )

        # Duplicate detection
        is_dup = bool(doc.is_duplicate)
        dup_of: str | None = None
        if rules.duplicate_detection.enable_sha256_check and doc.sha256:
            sha = doc.sha256.strip().lower()
            if sha in seen_sha256:
                is_dup = True
                dup_of = seen_sha256[sha]
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="QUAL_DUPLICATE_SHA256",
                        category="DUPLICATE_DETECTION",
                        severity=IssueSeverity.MEDIUM,
                        document_id=doc.document_id,
                        related_document_ids=[dup_of],
                        field_name="sha256",
                        expected_value="unique file hash",
                        observed_value=f"matches {dup_of}",
                        message=f"Exact duplicate file detected (SHA-256 matches document '{dup_of}').",
                        recommended_action="Deduplicate document before underwriting.",
                    )
                )
            else:
                seen_sha256[sha] = doc.document_id
        elif doc.is_duplicate:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="QUAL_DUPLICATE_FLAGGED",
                    category="DUPLICATE_DETECTION",
                    severity=IssueSeverity.MEDIUM,
                    document_id=doc.document_id,
                    message="Document is flagged as duplicate in upstream storage.",
                    recommended_action="Verify whether a duplicate upload can be removed.",
                )
            )

        if (
            not dup_of
            and rules.duplicate_detection.enable_field_fingerprint_check
        ):
            fp = _doc_field_fingerprint(doc)
            if fp and fp in seen_fingerprint:
                dup_of = seen_fingerprint[fp]
                is_dup = True
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="QUAL_DUPLICATE_CONTENT",
                        category="DUPLICATE_DETECTION",
                        severity=rules.duplicate_detection.same_type_period_collision_severity,
                        document_id=doc.document_id,
                        related_document_ids=[dup_of],
                        message=(
                            f"Near-duplicate document detected: same category and extracted "
                            f"identifiers/period as '{dup_of}'."
                        ),
                        requires_human_review=True,
                        recommended_action="Confirm which document version is authoritative.",
                    )
                )
            elif fp:
                seen_fingerprint[fp] = doc.document_id

        # OCR confidence checks (document level)
        if doc.ocr_confidence is not None:
            if doc.ocr_confidence < rules.ocr_confidence.document_critical_min:
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="QUAL_OCR_CRITICAL",
                        category="OCR_QUALITY",
                        severity=IssueSeverity.CRITICAL,
                        document_id=doc.document_id,
                        field_name="ocr_confidence",
                        expected_value=f">= {rules.ocr_confidence.document_min_pass:.2f}",
                        observed_value=f"{doc.ocr_confidence:.2f}",
                        message=(
                            f"Document OCR confidence is critically low ({doc.ocr_confidence:.2f}); "
                            "extracted data is unreliable."
                        ),
                        requires_human_review=True,
                        recommended_action="Request higher-resolution scan or manually key all fields.",
                    )
                )
                review_items.append(
                    _make_review_item(
                        application_id=doc.application_id,
                        document_id=doc.document_id,
                        field_name="__document_ocr__",
                        extracted_value=f"confidence={doc.ocr_confidence:.2f}",
                        ocr_confidence=doc.ocr_confidence,
                        reason="Critically low document OCR confidence",
                        severity=IssueSeverity.CRITICAL,
                        suggested_action="Request re-upload or perform full manual verification.",
                    )
                )
            elif doc.ocr_confidence < rules.ocr_confidence.document_min_pass:
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="QUAL_OCR_LOW",
                        category="OCR_QUALITY",
                        severity=IssueSeverity.MEDIUM,
                        document_id=doc.document_id,
                        field_name="ocr_confidence",
                        expected_value=f">= {rules.ocr_confidence.document_min_pass:.2f}",
                        observed_value=f"{doc.ocr_confidence:.2f}",
                        message=f"Document OCR confidence is below pass threshold ({doc.ocr_confidence:.2f}).",
                        requires_human_review=True,
                        recommended_action="Spot-check extracted key fields against source image.",
                    )
                )

        # Field-level OCR confidence & manual review flags
        for field_rec in doc.extracted_fields:
            fname_low = field_rec.field_name.lower()
            is_crit_field = fname_low in critical_fields
            conf = field_rec.confidence
            needs_rev = field_rec.needs_manual_review or (
                conf is not None and conf < rules.ocr_confidence.field_min_pass
            )
            if not needs_rev:
                continue

            if conf is not None and conf < rules.ocr_confidence.field_manual_review_min:
                sev = IssueSeverity.HIGH if is_crit_field else IssueSeverity.MEDIUM
            else:
                sev = IssueSeverity.MEDIUM if is_crit_field else IssueSeverity.LOW

            reason = (
                f"Low field OCR confidence ({conf:.2f})"
                if conf is not None
                else "Upstream OCR marked field for manual review"
            )
            issues.append(
                _make_issue(
                    counter,
                    rule_id="QUAL_FIELD_OCR_LOW",
                    category="OCR_QUALITY",
                    severity=sev,
                    document_id=doc.document_id,
                    field_name=field_rec.field_name,
                    expected_value=f">= {rules.ocr_confidence.field_min_pass:.2f}",
                    observed_value=f"{conf:.2f}" if conf is not None else "flagged",
                    message=f"Field '{field_rec.field_name}': {reason}.",
                    requires_human_review=True,
                    recommended_action="Verify extracted value visually on source page.",
                )
            )
            review_items.append(
                _make_review_item(
                    application_id=doc.application_id,
                    document_id=doc.document_id,
                    field_name=field_rec.field_name,
                    extracted_value=field_rec.field_value or field_rec.numeric_value,
                    ocr_confidence=conf,
                    reason=reason,
                    severity=sev,
                    suggested_action=f"Verify '{field_rec.field_name}' on page {field_rec.source_page or 1}.",
                )
            )

        summaries[doc.document_id] = DocumentVerificationSummary(
            document_id=doc.document_id,
            declared_doc_type=declared,
            detected_doc_type=detected_canonical,
            classification_status=classification_status,
            classification_confidence=detected_conf,
            ocr_confidence=doc.ocr_confidence,
            page_count=doc.page_count,
            missing_pages=missing_pages,
            is_duplicate=is_dup,
            duplicate_of_document_id=dup_of,
            status=CheckStatus.PASS,
        )

    return issues, review_items, summaries
