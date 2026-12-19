"""Deterministic validators for Indian MSME identifiers, dates, and financial amounts."""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any

from agents.doc_verify.schemas.output import VerificationIssue
from agents.doc_verify.schemas.rules import IssueSeverity, ValidationRuleSet

PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
MASKED_PAN_RE = re.compile(r"^[A-Z*X]{5}\d{4}[A-Z]$")
GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-\d{2}-\d{7}$")
MASKED_AADHAAR_RE = re.compile(r"^[X*]{4}[-\s]?[X*]{4}[-\s]?\d{4}$", re.I)
RAW_AADHAAR_RE = re.compile(r"^\d{4}[-\s]?\d{4}[-\s]?\d{4}$")

_GST_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
VALID_GST_STATE_CODES: frozenset[str] = frozenset(
    {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
)
VALID_PAN_ENTITY_CODES: frozenset[str] = frozenset(
    {"A", "B", "C", "F", "G", "H", "J", "L", "P", "T"}
)

_DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)

_NON_NEGATIVE_FIELDS: frozenset[str] = frozenset(
    {
        "revenue",
        "turnover",
        "annual_turnover",
        "gross_receipts",
        "taxable_value",
        "total_assets",
        "total_liabilities",
        "total_credits",
        "total_debits",
        "tax_paid",
        "gstr1_outward_taxable_value",
        "gstr3b_outward_taxable_value",
    }
)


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


def compute_gstin_checksum(first_14: str) -> str:
    """Compute official Indian GSTIN mod-36 check character for the first 14 chars."""
    factor = 2
    total = 0
    mod = len(_GST_CHARSET)
    for ch in reversed(first_14.upper()):
        code_point = _GST_CHARSET.index(ch)
        addend = factor * code_point
        factor = 1 if factor == 2 else 2
        addend = (addend // mod) + (addend % mod)
        total += addend
    check_code_point = (mod - (total % mod)) % mod
    return _GST_CHARSET[check_code_point]


def parse_date(value: Any) -> date | None:
    """Parse common Indian and ISO date strings into `datetime.date`."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    # Strip trailing time component if ISO timestamp
    if "T" in text:
        text = text.split("T", 1)[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(value: Any) -> float | None:
    """Parse INR-formatted numeric amounts (`₹12,50,000.50`, `(5000)`, `Rs. 10000`)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        return fval if math.isfinite(fval) else None
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    cleaned = re.sub(r"[₹$,\s()]", "", text)
    cleaned = re.sub(r"^(?:INR|RS\.?)", "", cleaned, flags=re.I)
    if not cleaned:
        return None
    try:
        num = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(num):
        return None
    return -abs(num) if negative else num


def validate_pan_value(
    pan: str | None,
    *,
    document_id: str | None,
    counter: list[int],
    allow_masked: bool = False,
) -> list[VerificationIssue]:
    issues: list[VerificationIssue] = []
    if not pan or not str(pan).strip():
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_PAN_MISSING",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="pan_number",
                message="PAN number is missing.",
                requires_human_review=True,
                recommended_action="Re-upload a clear PAN card or manually enter the PAN.",
            )
        )
        return issues

    cleaned = str(pan).strip().upper()
    if allow_masked and MASKED_PAN_RE.match(cleaned) and ("*" in cleaned or cleaned.startswith("XXXXX")):
        return issues

    if not PAN_RE.match(cleaned):
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_PAN_INVALID",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.CRITICAL,
                document_id=document_id,
                field_name="pan_number",
                expected_value="AAAAA9999A (10 chars)",
                observed_value=f"len={len(cleaned)}",
                message="PAN number does not match the mandatory 10-character Indian PAN format.",
                recommended_action="Verify PAN card image and correct OCR extraction or reject invalid PAN.",
            )
        )
        return issues

    if cleaned[3] not in VALID_PAN_ENTITY_CODES:
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_PAN_ENTITY_CODE",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="pan_number",
                expected_value=f"4th char in {sorted(VALID_PAN_ENTITY_CODES)}",
                observed_value=cleaned[3],
                message=f"PAN 4th character '{cleaned[3]}' is not a standard entity status code.",
                requires_human_review=True,
                recommended_action="Manually inspect PAN card to confirm taxpayer category.",
            )
        )
    return issues


def validate_gstin_value(
    gstin: str | None,
    *,
    document_id: str | None,
    counter: list[int],
    expected_pan: str | None = None,
) -> list[VerificationIssue]:
    issues: list[VerificationIssue] = []
    if not gstin or not str(gstin).strip():
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_GSTIN_MISSING",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="gstin",
                message="GSTIN is missing from GST document.",
                requires_human_review=True,
                recommended_action="Request clear GST certificate/return or verify field manually.",
            )
        )
        return issues

    cleaned = str(gstin).strip().upper()
    if not GSTIN_RE.match(cleaned):
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_GSTIN_INVALID",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.CRITICAL,
                document_id=document_id,
                field_name="gstin",
                expected_value="15-char Indian GSTIN format",
                observed_value=f"len={len(cleaned)}",
                message="GSTIN does not match the mandatory 15-character Indian GSTIN structure.",
                recommended_action="Reject malformed GSTIN and request valid GST certificate.",
            )
        )
        return issues

    state_code = cleaned[:2]
    if state_code not in VALID_GST_STATE_CODES:
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_GSTIN_STATE_CODE",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="gstin",
                expected_value="01-38, 97, or 99",
                observed_value=state_code,
                message=f"GSTIN state code '{state_code}' is not a valid Indian GST state/UT code.",
                recommended_action="Confirm GST registration state code.",
            )
        )

    expected_check = compute_gstin_checksum(cleaned[:14])
    if cleaned[14] != expected_check:
        issues.append(
            _make_issue(
                counter,
                rule_id="FMT_GSTIN_CHECKSUM",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.CRITICAL,
                document_id=document_id,
                field_name="gstin",
                expected_value=f"checksum={expected_check}",
                observed_value=f"checksum={cleaned[14]}",
                message="GSTIN mod-36 check digit failed verification (possible OCR error or invalid GSTIN).",
                requires_human_review=True,
                recommended_action="Re-check GSTIN digits against source PDF image.",
            )
        )

    if expected_pan and PAN_RE.match(expected_pan.strip().upper()):
        embedded_pan = cleaned[2:12]
        if embedded_pan != expected_pan.strip().upper():
            issues.append(
                _make_issue(
                    counter,
                    rule_id="XDOC_GSTIN_PAN_MISMATCH",
                    category="CROSS_DOCUMENT",
                    severity=IssueSeverity.CRITICAL,
                    document_id=document_id,
                    field_name="gstin",
                    expected_value="matches borrower PAN (masked)",
                    observed_value="embedded PAN differs",
                    message="PAN embedded within GSTIN (chars 3-12) does not match borrower PAN.",
                    recommended_action="Escalate entity identity mismatch before underwriting.",
                )
            )
    return issues


def validate_ifsc_value(
    ifsc: str | None,
    *,
    document_id: str | None,
    counter: list[int],
) -> list[VerificationIssue]:
    if not ifsc or not str(ifsc).strip():
        return []
    cleaned = str(ifsc).strip().upper()
    if not IFSC_RE.match(cleaned):
        return [
            _make_issue(
                counter,
                rule_id="FMT_IFSC_INVALID",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="ifsc_code",
                expected_value="AAAA0XXXXXX (11 chars, 5th char '0')",
                observed_value=cleaned,
                message=f"IFSC code '{cleaned}' does not match RBI 11-character format.",
                requires_human_review=True,
                recommended_action="Verify bank branch IFSC code against bank statement header.",
            )
        ]
    return []


def validate_udyam_value(
    udyam: str | None,
    *,
    document_id: str | None,
    counter: list[int],
) -> list[VerificationIssue]:
    if not udyam or not str(udyam).strip():
        return []
    cleaned = str(udyam).strip().upper()
    if not UDYAM_RE.match(cleaned):
        return [
            _make_issue(
                counter,
                rule_id="FMT_UDYAM_INVALID",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="udyam_number",
                expected_value="UDYAM-XX-00-0000000",
                observed_value=cleaned,
                message=f"Udyam registration number '{cleaned}' does not match standard format.",
                requires_human_review=True,
                recommended_action="Check Udyam registration certificate OCR extraction.",
            )
        ]
    return []


def validate_aadhaar_value(
    aadhaar: str | None,
    *,
    document_id: str | None,
    counter: list[int],
) -> list[VerificationIssue]:
    if not aadhaar or not str(aadhaar).strip():
        return []
    cleaned = str(aadhaar).strip()
    if RAW_AADHAAR_RE.match(cleaned):
        return [
            _make_issue(
                counter,
                rule_id="SEC_UNMASKED_AADHAAR",
                category="PRIVACY_COMPLIANCE",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="aadhaar_masked",
                expected_value="XXXX-XXXX-9999",
                observed_value="unmasked 12-digit value detected",
                message="Unmasked Aadhaar number detected in extracted data; must be masked per UIDAI norms.",
                recommended_action="Mask first 8 digits immediately in upstream storage.",
            )
        ]
    if not MASKED_AADHAAR_RE.match(cleaned):
        return [
            _make_issue(
                counter,
                rule_id="FMT_AADHAAR_INVALID",
                category="FORMAT_VALIDATION",
                severity=IssueSeverity.MEDIUM,
                document_id=document_id,
                field_name="aadhaar_masked",
                expected_value="XXXX-XXXX-9999",
                observed_value=cleaned,
                message="Masked Aadhaar value does not conform to expected format.",
                requires_human_review=True,
                recommended_action="Confirm masked Aadhaar suffix manually.",
            )
        ]
    return []


def validate_document_dates_and_amounts(
    *,
    document_id: str,
    doc_type: str,
    fields: dict[str, Any],
    rules: ValidationRuleSet,
    counter: list[int],
    reference_date: date | None = None,
) -> list[VerificationIssue]:
    issues: list[VerificationIssue] = []
    today = reference_date or date.today()
    max_age = rules.financial_tolerances.max_document_age_days

    date_keys = [
        k for k in fields
        if any(tok in k for tok in ("date", "dob", "incorporation", "expiry", "valid_until"))
    ]
    parsed_dates: dict[str, date] = {}
    for key in date_keys:
        raw_val = fields[key]
        if raw_val in (None, ""):
            continue
        parsed = parse_date(raw_val)
        if parsed is None:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FMT_DATE_INVALID",
                    category="FORMAT_VALIDATION",
                    severity=IssueSeverity.MEDIUM,
                    document_id=document_id,
                    field_name=key,
                    observed_value=str(raw_val),
                    message=f"Date field '{key}' could not be parsed cleanly.",
                    requires_human_review=True,
                    recommended_action="Verify date format (DD-MM-YYYY or YYYY-MM-DD) manually.",
                )
            )
            continue
        parsed_dates[key] = parsed

        if "expiry" not in key and "valid_until" not in key and parsed > today:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FMT_DATE_FUTURE",
                    category="DATE_VALIDATION",
                    severity=IssueSeverity.HIGH,
                    document_id=document_id,
                    field_name=key,
                    expected_value=f"<= {today.isoformat()}",
                    observed_value=parsed.isoformat(),
                    message=f"Historical date field '{key}' is in the future ({parsed.isoformat()}).",
                    requires_human_review=True,
                    recommended_action="Inspect document date for OCR misread or tampering.",
                )
            )

        if ("expiry" in key or "valid_until" in key) and parsed < today:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FMT_DOCUMENT_EXPIRED",
                    category="DATE_VALIDATION",
                    severity=IssueSeverity.HIGH,
                    document_id=document_id,
                    field_name=key,
                    expected_value=f">= {today.isoformat()}",
                    observed_value=parsed.isoformat(),
                    message=f"Document field '{key}' indicates expiry on {parsed.isoformat()}.",
                    recommended_action="Request renewed/valid document from borrower.",
                )
            )

        if key in ("statement_end_date", "filing_date", "as_of_date"):
            age_days = (today - parsed).days
            if age_days > max_age:
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="FMT_DOCUMENT_STALE",
                        category="DATE_VALIDATION",
                        severity=IssueSeverity.MEDIUM,
                        document_id=document_id,
                        field_name=key,
                        expected_value=f"age <= {max_age} days",
                        observed_value=f"age={age_days} days ({parsed.isoformat()})",
                        message=f"Document date '{key}' is older than configured threshold ({age_days} days).",
                        recommended_action="Request updated document if required by underwriting policy.",
                    )
                )

    inc_date = parsed_dates.get("date_of_incorporation") or parsed_dates.get("incorporation_date")
    reg_date = parsed_dates.get("registration_date")
    if inc_date and reg_date and reg_date < inc_date:
        issues.append(
            _make_issue(
                counter,
                rule_id="DATE_ORDER_INVALID",
                category="DATE_VALIDATION",
                severity=IssueSeverity.HIGH,
                document_id=document_id,
                field_name="registration_date",
                expected_value=f">= {inc_date.isoformat()}",
                observed_value=reg_date.isoformat(),
                message="Registration date precedes date of incorporation.",
                requires_human_review=True,
                recommended_action="Verify incorporation and registration dates on source certificate.",
            )
        )

    # Financial amount checks
    amount_markers = (
        "balance", "revenue", "turnover", "receipt", "profit", "income",
        "asset", "liabilit", "equity", "taxable", "credit", "debit", "amount",
        "cgst", "sgst", "igst", "cess", "tax_paid",
    )
    parsed_amounts: dict[str, float] = {}
    for key, raw_val in fields.items():
        if raw_val in (None, "") or isinstance(raw_val, (list, dict, bool)):
            continue
        if not any(m in key for m in amount_markers):
            continue
        amt = parse_amount(raw_val)
        if amt is None:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FMT_AMOUNT_INVALID",
                    category="FINANCIAL_VALIDATION",
                    severity=IssueSeverity.MEDIUM,
                    document_id=document_id,
                    field_name=key,
                    observed_value=str(raw_val),
                    message=f"Financial field '{key}' is not a valid finite numeric amount.",
                    requires_human_review=True,
                    recommended_action="Verify numeric value against source document table.",
                )
            )
            continue
        parsed_amounts[key] = amt
        if key in _NON_NEGATIVE_FIELDS and amt < 0:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FMT_AMOUNT_NEGATIVE",
                    category="FINANCIAL_VALIDATION",
                    severity=IssueSeverity.HIGH,
                    document_id=document_id,
                    field_name=key,
                    expected_value=">= 0",
                    observed_value=f"{amt:,.2f}",
                    message=f"Financial field '{key}' cannot be negative ({amt:,.2f}).",
                    requires_human_review=True,
                    recommended_action="Verify sign and OCR extraction for negative value.",
                )
            )

    # Balance Sheet accounting equation check
    if "BALANCE_SHEET" in doc_type.upper() or "FINANCIAL" in doc_type.upper():
        assets = parsed_amounts.get("total_assets")
        liabilities = parsed_amounts.get("total_liabilities")
        equity = parsed_amounts.get("equity") or parsed_amounts.get("net_worth") or 0.0
        if assets is not None and liabilities is not None:
            # Handle both conventions: liabilities includes equity vs liabilities + equity == assets
            diff_direct = abs(assets - liabilities)
            diff_with_eq = abs(assets - (liabilities + equity))
            tol = rules.financial_tolerances.balance_sheet_diff_tolerance_inr
            if min(diff_direct, diff_with_eq) > tol:
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="FIN_BALANCE_SHEET_IMBALANCE",
                        category="FINANCIAL_VALIDATION",
                        severity=IssueSeverity.HIGH,
                        document_id=document_id,
                        field_name="total_assets",
                        expected_value=f"approx {liabilities + equity:,.2f}",
                        observed_value=f"{assets:,.2f}",
                        message=(
                            f"Balance sheet equation does not balance (assets={assets:,.2f}, "
                            f"liabilities={liabilities:,.2f}, equity={equity:,.2f})."
                        ),
                        requires_human_review=True,
                        recommended_action="Verify audited balance sheet line items and OCR table extraction.",
                    )
                )

    # Bank statement balance continuity check
    transactions = fields.get("transactions")
    if "BANK" in doc_type.upper() and isinstance(transactions, list) and transactions:
        prev_bal = parsed_amounts.get("opening_balance")
        tol = rules.financial_tolerances.balance_continuity_tolerance_inr
        discontinuities = 0
        for row in transactions:
            if not isinstance(row, dict):
                continue
            debit = parse_amount(row.get("debit")) or 0.0
            credit = parse_amount(row.get("credit")) or 0.0
            bal = parse_amount(row.get("balance"))
            if prev_bal is not None and bal is not None:
                expected = round(prev_bal - debit + credit, 2)
                if abs(expected - bal) > tol:
                    discontinuities += 1
            if bal is not None:
                prev_bal = bal
        if discontinuities > 0:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FIN_BANK_BALANCE_DISCONTINUITY",
                    category="FINANCIAL_VALIDATION",
                    severity=IssueSeverity.CRITICAL,
                    document_id=document_id,
                    field_name="transactions",
                    expected_value="0 continuity breaks",
                    observed_value=f"{discontinuities} continuity break(s)",
                    message=(
                        f"Bank statement has {discontinuities} running-balance discontinuity(ies) "
                        "(potential missing pages, OCR row loss, or alteration)."
                    ),
                    requires_human_review=True,
                    recommended_action="Check for missing statement pages and verify raw PDF transactions.",
                )
            )

    return issues
