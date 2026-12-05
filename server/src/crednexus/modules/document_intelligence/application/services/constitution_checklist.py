"""HDFC Bank-Aligned MSME Constitution & Turnover Document Checklist.

Encodes standard Indian MSME banking documentation rules for:
1. Universal KYC, Bank Statements (6+ months), ITR (2 years), Financials (2 years),
   and Business Continuity Proof (GST / Udyam / Trade License).
2. Entity-constitution legal documents (Proprietorship, Partnership, LLP, Pvt/Public Ltd).
3. Turnover > INR 7.5 Crore (75,000,000) Working Capital requirements:
   Auditor's & Director's Reports, Financial Projections covering full facility tenure,
   and Fund-Based / Non-Fund-Based facility eligibility (CC/OD, LC, BG, Packing Credit,
   Bill Discounting, Structured Cash Flow Finance).
"""

from __future__ import annotations

from typing import Any

HIGH_TURNOVER_THRESHOLD_INR = 75_000_000.0  # INR 7.5 Crore


def _doc_types_present(documents: list[dict[str, Any]]) -> set[str]:
    present: set[str] = set()
    for doc in documents:
        status = str(doc.get("status", doc.get("processing_status", ""))).lower()
        if status in ("missing",):
            continue
        doc_type = str(doc.get("doc_type") or "").upper()
        file_name = str(doc.get("file_name") or "").upper()
        if doc_type:
            present.add(doc_type)
        if file_name:
            present.add(file_name)
    return present


def _has_keyword(tokens: set[str], keywords: tuple[str, ...]) -> bool:
    return any(any(kw in tok for kw in keywords) for tok in tokens)


def evaluate_hdfc_msme_checklist(
    *,
    borrower: dict[str, Any],
    documents: list[dict[str, Any]],
    kyc: dict[str, Any] | None = None,
    udyam: dict[str, Any] | None = None,
    itr_records: list[dict[str, Any]] | None = None,
    financial_statements: list[dict[str, Any]] | None = None,
    transactions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate required MSME documents against constitution and >7.5 Cr turnover rules."""
    constitution = str(borrower.get("constitution") or "Proprietorship").strip()
    turnover = float(borrower.get("annual_turnover_ttm_inr") or 0.0)
    is_high_turnover = turnover > HIGH_TURNOVER_THRESHOLD_INR

    doc_tokens = _doc_types_present(documents)
    kyc = kyc or {}
    udyam = udyam or {}
    itr_count = len(itr_records or [])
    fs_count = len(financial_statements or [])
    txn_months = len({str(t.get("txn_date", ""))[:7] for t in (transactions or []) if t.get("txn_date")})

    items: list[dict[str, Any]] = [
        {
            "doc_code": "PAN_CARD",
            "label": "Company / Firm / Promoter PAN Card",
            "category": "KYC",
            "mandatory": True,
            "status": "PROVIDED"
            if kyc.get("pan_masked") or _has_keyword(doc_tokens, ("PAN", "KYC"))
            else "MISSING",
        },
        {
            "doc_code": "KYC_ID_ADDR",
            "label": "Identity & Address Proof (Aadhaar / Passport / Utility Bill)",
            "category": "KYC",
            "mandatory": True,
            "status": "PROVIDED"
            if str(kyc.get("kyc_overall_status", "")).lower() in ("complete", "verified", "pending")
            or _has_keyword(doc_tokens, ("AADHAAR", "PASSPORT", "KYC", "ADDRESS"))
            else "MISSING",
        },
        {
            "doc_code": "BANK_STATEMENT_6M",
            "label": "Primary Business Bank Statement (min 6 months)",
            "category": "Financial",
            "mandatory": True,
            "status": "PROVIDED"
            if txn_months >= 6 or _has_keyword(doc_tokens, ("BANK", "STATEMENT"))
            else "MISSING",
        },
        {
            "doc_code": "ITR_2Y",
            "label": "Income Tax Returns + Computation (past 2 years)",
            "category": "Financial",
            "mandatory": True,
            "status": "PROVIDED"
            if itr_count >= 2 or _has_keyword(doc_tokens, ("ITR",))
            else "MISSING",
        },
        {
            "doc_code": "AUDITED_FS_2Y",
            "label": "CA-Certified / Audited Balance Sheet & P&L (2 years)",
            "category": "Financial",
            "mandatory": True,
            "status": "PROVIDED"
            if fs_count >= 2 or _has_keyword(doc_tokens, ("BALANCE_SHEET", "FINANCIAL", "PROFIT_LOSS", "AUDITED"))
            else "MISSING",
        },
        {
            "doc_code": "BUSINESS_CONTINUITY",
            "label": "Business Continuity Proof (GST Certificate / Udyam / Trade License)",
            "category": "KYB",
            "mandatory": True,
            "status": "PROVIDED"
            if udyam.get("udyam_number")
            or udyam.get("registration_status")
            or _has_keyword(doc_tokens, ("GST", "UDYAM", "TRADE_LICENSE"))
            else "MISSING",
        },
    ]

    const_lower = constitution.lower()
    if "proprietor" in const_lower:
        items.append(
            {
                "doc_code": "PROPRIETORSHIP_DECL",
                "label": "Sole Proprietorship Declaration",
                "category": "Legal",
                "mandatory": True,
                "status": "PROVIDED"
                if _has_keyword(doc_tokens, ("PROPRIETOR", "DECLARATION"))
                else "MISSING",
            }
        )
    elif "partner" in const_lower:
        items.append(
            {
                "doc_code": "PARTNERSHIP_DEED",
                "label": "Certified Copy of Partnership Deed",
                "category": "Legal",
                "mandatory": True,
                "status": "PROVIDED"
                if _has_keyword(doc_tokens, ("PARTNERSHIP", "DEED"))
                else "MISSING",
            }
        )
    elif "llp" in const_lower:
        items.append(
            {
                "doc_code": "LLP_AGREEMENT",
                "label": "LLP Incorporation Certificate & LLP Agreement",
                "category": "Legal",
                "mandatory": True,
                "status": "PROVIDED"
                if _has_keyword(doc_tokens, ("LLP", "INCORPORATION"))
                else "MISSING",
            }
        )
    else:
        items.extend(
            [
                {
                    "doc_code": "MOA_AOA",
                    "label": "Certified MoA & AoA (Director Certified)",
                    "category": "Legal",
                    "mandatory": True,
                    "status": "PROVIDED"
                    if _has_keyword(doc_tokens, ("MOA", "AOA", "INCORPORATION"))
                    else "MISSING",
                },
                {
                    "doc_code": "BOARD_RESOLUTION",
                    "label": "Original Board Resolution for Credit Facility",
                    "category": "Legal",
                    "mandatory": True,
                    "status": "PROVIDED"
                    if _has_keyword(doc_tokens, ("BOARD", "RESOLUTION"))
                    else "MISSING",
                },
            ]
        )

    if is_high_turnover:
        items.extend(
            [
                {
                    "doc_code": "AUDITOR_DIRECTOR_REPORT",
                    "label": "Auditor's & Director's Report (or Signed Provisional Financials)",
                    "category": "WC > 7.5 Cr",
                    "mandatory": True,
                    "status": "PROVIDED"
                    if _has_keyword(doc_tokens, ("AUDITOR", "DIRECTOR", "PROVISIONAL"))
                    else "MISSING",
                },
                {
                    "doc_code": "FINANCIAL_PROJECTIONS",
                    "label": "Financial Projections Covering Facility Tenure (with DSCR)",
                    "category": "WC > 7.5 Cr",
                    "mandatory": True,
                    "status": "PROVIDED"
                    if _has_keyword(doc_tokens, ("PROJECTION", "CMA", "DSCR"))
                    else "MISSING",
                },
            ]
        )

    provided_count = sum(1 for item in items if item["status"] == "PROVIDED")
    missing_count = len(items) - provided_count
    return {
        "constitution": constitution,
        "turnover_bracket": "GT_7_5_CR" if is_high_turnover else "LE_7_5_CR",
        "turnover_bracket_label": "Turnover > INR 7.5 Cr (Mid-Corporate WC)"
        if is_high_turnover
        else "Turnover <= INR 7.5 Cr (Standard MSME)",
        "total_required": len(items),
        "provided_count": provided_count,
        "missing_count": missing_count,
        "items": items,
    }
