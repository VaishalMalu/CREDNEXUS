"""Evidence-based Document Classifier for Indian MSME Documents."""

from __future__ import annotations

import re

from modules.document_intelligence.domain.document_schemas import ClassificationResult

CLASSIFICATION_RULES: dict[str, tuple[str, ...]] = {
    "PAN": ("permanent account number", "income tax department", "govt. of india"),
    "AADHAAR": ("unique identification authority", "aadhaar", "uidai", "mera aadhaar"),
    "GST_REGISTRATION": ("certificate of registration", "goods and services tax", "gstin", "principal place of business"),
    "GST_RETURN": ("gstr-1", "gstr-3b", "gstr-2a", "taxable value", "cgst", "sgst", "igst"),
    "UDYAM_CERT": ("udyam registration certificate", "udyam-", "ministry of micro, small"),
    "BANK_STATEMENT": ("statement of account", "opening balance", "closing balance", "ifsc", "debit", "credit"),
    "ITR": ("indian income tax return", "assessment year", "gross total income", "acknowledgement number"),
    "BALANCE_SHEET": ("balance sheet", "total assets", "total liabilities", "shareholders funds"),
    "PROFIT_AND_LOSS": ("profit and loss", "revenue from operations", "net profit", "expenditure"),
    "BUSINESS_REGISTRATION": ("certificate of incorporation", "memorandum of association", "partnership deed", "llp"),
}

_COMPATIBLE_USER_TYPES: dict[str, set[str]] = {
    "FINANCIAL_STATEMENT": {"BALANCE_SHEET", "PROFIT_AND_LOSS", "FINANCIAL_STATEMENT"},
}


def classify_document(
    *,
    full_text: str,
    user_selected_doc_type: str | None = None,
) -> ClassificationResult:
    """Classify document from actual extracted text; never trust user selection alone."""
    lower = full_text.lower()
    scores: dict[str, list[str]] = {}

    for doc_type, keywords in CLASSIFICATION_RULES.items():
        matched = [kw for kw in keywords if kw in lower]
        if matched:
            scores[doc_type] = matched

    # Boost with structural regexes
    if re.search(r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b", full_text, re.I):
        scores.setdefault("UDYAM_CERT", []).append("regex:UDYAM_NUMBER")
    if re.search(r"\b[A-Z]{5}\d{4}[A-Z]\b", full_text):
        scores.setdefault("PAN", []).append("regex:PAN_NUMBER")

    if not scores:
        return ClassificationResult(
            detected_doc_type="UNKNOWN",
            user_selected_doc_type=user_selected_doc_type,
            type_mismatch=bool(user_selected_doc_type),
            classification_status="UNSUPPORTED",
            confidence=None,
            evidence=[],
        )

    normalized_user = user_selected_doc_type.upper() if user_selected_doc_type else None
    compatible = (
        _COMPATIBLE_USER_TYPES.get(normalized_user, {normalized_user})
        if normalized_user
        else set()
    )
    ranked = sorted(
        scores.items(),
        key=lambda kv: (len(kv[1]), kv[0] in compatible),
        reverse=True,
    )
    best_type, best_evidence = ranked[0]
    ambiguous = len(ranked) > 1 and len(ranked[1][1]) == len(best_evidence)

    total_keywords = max(1, len(CLASSIFICATION_RULES.get(best_type, ())))
    calc_conf = round(min(1.0, len(best_evidence) / total_keywords), 3)

    mismatch = bool(normalized_user and best_type not in compatible)

    return ClassificationResult(
        detected_doc_type=best_type,
        user_selected_doc_type=user_selected_doc_type,
        type_mismatch=mismatch,
        classification_status="AMBIGUOUS" if ambiguous else "CLASSIFIED",
        confidence=calc_conf,
        evidence=best_evidence,
    )
