"""Deterministic validators, fuzzy matching, decision matrix & readiness gate for doc_verify."""

from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import Any

from agents.doc_verify.schemas import (
    SEVERITY_RANK,
    AmbiguousDiscrepancy,
    ApplicationContext,
    CheckStatus,
    CompletenessSummary,
    CrossDocumentCheck,
    DocumentRecord,
    DocumentVerificationSummary,
    FinancialAnalysisHandoff,
    HumanReviewItem,
    IssueSeverity,
    RequiredDocumentSpec,
    ValidationRuleSet,
    VerificationDecision,
    VerificationIssue,
)
from infrastructure.security.pii_masker import mask_gstin, mask_pan

try:
    from rapidfuzz import fuzz as _rf_fuzz  # type: ignore

    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    _rf_fuzz = None
    RAPIDFUZZ_AVAILABLE = False

_PUNCT_RE = re.compile(r"[^a-z0-9\s]")
_SPACE_RE = re.compile(r"\s+")

_LEGAL_SUFFIX_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bm\s*/\s*s\.?\b", re.I),
    re.compile(r"\bprivate\s+limited\b", re.I),
    re.compile(r"\bpvt\.?\s*ltd\.?\b", re.I),
    re.compile(r"\blimited\s+liability\s+partnership\b", re.I),
    re.compile(r"\bllp\b", re.I),
    re.compile(r"\blimited\b", re.I),
    re.compile(r"\bltd\.?\b", re.I),
    re.compile(r"\band\s+co\.?\b", re.I),
    re.compile(r"\b&\s*co\.?\b", re.I),
    re.compile(r"\bcompany\b", re.I),
    re.compile(r"\benterprises?\b", re.I),
    re.compile(r"\bindustries\b", re.I),
    re.compile(r"\btraders?\b", re.I),
    re.compile(r"\bproprietorship\b", re.I),
    re.compile(r"\bshri\b|\bsmt\b|\bmr\.?\b|\bmrs\.?\b|\bms\.?\b", re.I),
)

_ADDRESS_ABBREVS: dict[str, str] = {
    "rd": "road",
    "st": "street",
    "str": "street",
    "ave": "avenue",
    "ngr": "nagar",
    "indl": "industrial",
    "ind": "industrial",
    "est": "estate",
    "dist": "district",
    "opp": "opposite",
    "nr": "near",
    "flr": "floor",
    "bldg": "building",
    "apt": "apartment",
    "blk": "block",
    "sec": "sector",
    "ph": "phase",
    "po": "post office",
    "tn": "tamil nadu",
    "mh": "maharashtra",
    "ka": "karnataka",
    "dl": "delhi",
    "gj": "gujarat",
    "up": "uttar pradesh",
}


@dataclass(frozen=True)
class FuzzyMatchResult:
    score: float  # 0..100
    exact_normalized: bool
    normalized_left: str
    normalized_right: str
    algorithm: str


def normalize_entity_name(name: str, *, strip_legal_suffixes: bool = True) -> str:
    """Normalize business or person name for comparison."""
    text = (name or "").lower().strip()
    if strip_legal_suffixes:
        for pat in _LEGAL_SUFFIX_PATTERNS:
            text = pat.sub(" ", text)
    text = text.replace("&", " and ")
    text = _PUNCT_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text).strip()
    return text


def normalize_address(address: str) -> str:
    """Normalize Indian postal addresses by expanding standard abbreviations."""
    text = (address or "").lower().strip()
    text = _PUNCT_RE.sub(" ", text)
    tokens = [_ADDRESS_ABBREVS.get(tok, tok) for tok in _SPACE_RE.sub(" ", text).split()]
    return " ".join(tokens).strip()


def _py_token_sort_ratio(a: str, b: str) -> float:
    sa = " ".join(sorted(a.split()))
    sb = " ".join(sorted(b.split()))
    return SequenceMatcher(None, sa, sb).ratio() * 100.0


def _py_token_set_ratio(a: str, b: str) -> float:
    ta = set(a.split())
    tb = set(b.split())
    if not ta or not tb:
        return 0.0
    common = sorted(ta & tb)
    diff_a = sorted(ta - tb)
    diff_b = sorted(tb - ta)
    t0 = " ".join(common)
    t1 = " ".join(common + diff_a).strip()
    t2 = " ".join(common + diff_b).strip()
    scores = [
        SequenceMatcher(None, t0, t1).ratio() * 100.0 if t0 else 0.0,
        SequenceMatcher(None, t0, t2).ratio() * 100.0 if t0 else 0.0,
        SequenceMatcher(None, t1, t2).ratio() * 100.0,
    ]
    return max(scores)


def compute_similarity(left: str, right: str) -> tuple[float, str]:
    """Return (0..100 score, engine_name) blending token_sort and token_set ratios."""
    if not left or not right:
        return 0.0, "empty"
    if left == right:
        return 100.0, "exact"

    if RAPIDFUZZ_AVAILABLE and _rf_fuzz is not None:
        sort_score = float(_rf_fuzz.token_sort_ratio(left, right))
        set_score = float(_rf_fuzz.token_set_ratio(left, right))
        # Blend to avoid over-crediting tiny subset matches like "Sri" vs "Sri Murugan Textiles"
        blended = round((0.6 * sort_score) + (0.4 * set_score), 2)
        return blended, "rapidfuzz"

    sort_score = _py_token_sort_ratio(left, right)
    set_score = _py_token_set_ratio(left, right)
    blended = round((0.6 * sort_score) + (0.4 * set_score), 2)
    return blended, "stdlib_difflib"


def match_names(left: str, right: str) -> FuzzyMatchResult:
    """Compare two person or business names."""
    norm_l = normalize_entity_name(left, strip_legal_suffixes=True)
    norm_r = normalize_entity_name(right, strip_legal_suffixes=True)
    # Fallback to non-stripped if stripping removed everything (e.g. "ABC Enterprises")
    if not norm_l:
        norm_l = normalize_entity_name(left, strip_legal_suffixes=False)
    if not norm_r:
        norm_r = normalize_entity_name(right, strip_legal_suffixes=False)
    score, algo = compute_similarity(norm_l, norm_r)
    return FuzzyMatchResult(
        score=score,
        exact_normalized=bool(norm_l and norm_l == norm_r),
        normalized_left=norm_l,
        normalized_right=norm_r,
        algorithm=algo,
    )


def match_addresses(left: str, right: str) -> FuzzyMatchResult:
    """Compare two Indian postal/business addresses."""
    norm_l = normalize_address(left)
    norm_r = normalize_address(right)
    score, algo = compute_similarity(norm_l, norm_r)
    return FuzzyMatchResult(
        score=score,
        exact_normalized=bool(norm_l and norm_l == norm_r),
        normalized_left=norm_l,
        normalized_right=norm_r,
        algorithm=algo,
    )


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


def _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
                _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
            _make_issue_fmt(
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
                _make_issue_fmt(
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
                _make_issue_fmt(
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
                _make_issue_fmt(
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
                    _make_issue_fmt(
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
            _make_issue_fmt(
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
                _make_issue_fmt(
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
                _make_issue_fmt(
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
                    _make_issue_fmt(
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
                _make_issue_fmt(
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


def _make_issue_qual(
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
                    _make_issue_qual(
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
                        _make_issue_qual(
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
                        _make_issue_qual(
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
                    _make_issue_qual(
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
                _make_issue_qual(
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
                    _make_issue_qual(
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
                _make_issue_qual(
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
                    _make_issue_qual(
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
                    _make_issue_qual(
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
                    _make_issue_qual(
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
                _make_issue_qual(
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


def _make_issue_comp(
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
                _make_issue_comp(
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
                _make_issue_comp(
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


def _pct_variance(a: float, b: float) -> float:
    denom = max(abs(a), abs(b), 1.0)
    return round((abs(a - b) / denom) * 100.0, 2)


def _make_issue_xdoc(
    counter: list[int],
    *,
    rule_id: str,
    category: str,
    severity: IssueSeverity,
    message: str,
    related_document_ids: list[str] | None = None,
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
        related_document_ids=related_document_ids or [],
        field_name=field_name,
        expected_value=expected_value,
        observed_value=observed_value,
        message=message,
        is_deterministic=True,
        requires_human_review=requires_human_review,
        recommended_action=recommended_action,
    )


def run_cross_document_validation(
    context: ApplicationContext,
    rules: ValidationRuleSet,
    counter: list[int],
) -> tuple[
    list[CrossDocumentCheck],
    list[VerificationIssue],
    list[AmbiguousDiscrepancy],
    list[HumanReviewItem],
]:
    """Compare identifiers and financial totals across borrower profile & all documents."""
    checks: list[CrossDocumentCheck] = []
    issues: list[VerificationIssue] = []
    ambiguous: list[AmbiguousDiscrepancy] = []
    review_items: list[HumanReviewItem] = []

    borrower = context.borrower
    chk_idx = 0

    def next_chk_id() -> str:
        nonlocal chk_idx
        chk_idx += 1
        return f"XCHK_{chk_idx:03d}"

    def add_ambiguity(
        *,
        category: str,
        doc_ids: list[str],
        field_name: str,
        left_val: str,
        right_val: str,
        reason: str,
        similarity: float | None = None,
        variance_pct: float | None = None,
        hint: str = "",
        severity: IssueSeverity = IssueSeverity.MEDIUM,
    ) -> str:
        disc_id = f"AMB_{uuid.uuid4().hex[:8].upper()}"
        ambiguous.append(
            AmbiguousDiscrepancy(
                discrepancy_id=disc_id,
                category=category,
                document_ids=doc_ids,
                field_name=field_name,
                left_value=left_val,
                right_value=right_val,
                similarity_score=similarity,
                variance_pct=variance_pct,
                reason_ambiguous=reason,
                deterministic_hint=hint,
            )
        )
        review_items.append(
            HumanReviewItem(
                review_id=f"REV_{uuid.uuid4().hex[:10].upper()}",
                application_id=context.application_id,
                document_id=doc_ids[0] if doc_ids else None,
                field_name=field_name,
                extracted_value=f"{left_val} vs {right_val}",
                reason=reason,
                severity=severity,
                suggested_action="Review ambiguous cross-document discrepancy before approving.",
            )
        )
        return disc_id

    # Collect structured values across all documents
    pans: dict[str, str] = {}
    gstins: dict[str, str] = {}
    udyams: dict[str, str] = {}
    ifscs: dict[str, str] = {}
    entity_names: dict[str, str] = {}
    owner_names: dict[str, str] = {}
    addresses: dict[str, str] = {}

    bank_credits: list[tuple[str, float]] = []
    gst_turnovers: list[tuple[str, float]] = []
    gstr1_vals: list[tuple[str, float]] = []
    gstr3b_vals: list[tuple[str, float]] = []
    itr_receipts: list[tuple[str, float]] = []
    fs_revenues: list[tuple[str, float]] = []

    if borrower.pan_number and PAN_RE.match(borrower.pan_number.strip().upper()):
        pans["BORROWER_PROFILE"] = borrower.pan_number.strip().upper()
    if borrower.gstin:
        gstins["BORROWER_PROFILE"] = borrower.gstin.strip().upper()
        if len(borrower.gstin.strip()) == 15:
            pans.setdefault("BORROWER_GSTIN_EMBEDDED", borrower.gstin.strip().upper()[2:12])
    if borrower.udyam_number:
        udyams["BORROWER_PROFILE"] = borrower.udyam_number.strip().upper()
    if borrower.ifsc_code:
        ifscs["BORROWER_PROFILE"] = borrower.ifsc_code.strip().upper()
    if borrower.legal_name or borrower.business_name:
        entity_names["BORROWER_PROFILE"] = borrower.legal_name or borrower.business_name
    if borrower.owner_name:
        owner_names["BORROWER_PROFILE"] = borrower.owner_name
    if borrower.registered_address or borrower.business_address:
        addresses["BORROWER_PROFILE"] = borrower.registered_address or borrower.business_address or ""

    for doc in context.documents:
        canon = canonical_doc_type(doc.doc_type)
        fmap = doc.get_field_map()
        label = f"{canon}:{doc.document_id}"

        pan_val = fmap.get("pan_number")
        if pan_val and PAN_RE.match(str(pan_val).strip().upper()):
            pans[label] = str(pan_val).strip().upper()

        gst_val = fmap.get("gstin")
        if gst_val:
            g_clean = str(gst_val).strip().upper()
            gstins[label] = g_clean
            if len(g_clean) == 15 and PAN_RE.match(g_clean[2:12]):
                pans[f"{label}:EMBEDDED"] = g_clean[2:12]

        udyam_val = fmap.get("udyam_number")
        if udyam_val:
            udyams[label] = str(udyam_val).strip().upper()

        ifsc_val = fmap.get("ifsc_code")
        if ifsc_val:
            ifscs[label] = str(ifsc_val).strip().upper()

        for nkey in ("legal_name", "enterprise_name", "trade_name", "account_holder_name", "business_name"):
            if fmap.get(nkey):
                entity_names[label] = str(fmap[nkey]).strip()
                break

        if canon in ("PAN", "AADHAAR") and fmap.get("name"):
            owner_names[label] = str(fmap["name"]).strip()

        for akey in ("principal_place_of_business", "registered_address", "business_address", "address"):
            if fmap.get(akey):
                addresses[label] = str(fmap[akey]).strip()
                break

        # Financial totals
        if canon == "BANK_STATEMENT":
            tot_cr = parse_amount(fmap.get("annualised_credits") or fmap.get("total_credits"))
            if tot_cr is not None and tot_cr > 0:
                bank_credits.append((doc.document_id, tot_cr))
        elif canon == "GST_RETURN":
            ret_type = str(fmap.get("return_type") or "").upper()
            tax_val = parse_amount(fmap.get("taxable_value"))
            if tax_val is not None:
                if "1" in ret_type:
                    gstr1_vals.append((doc.document_id, tax_val))
                elif "3B" in ret_type:
                    gstr3b_vals.append((doc.document_id, tax_val))
                else:
                    gst_turnovers.append((doc.document_id, tax_val))
            g1 = parse_amount(fmap.get("gstr1_outward_taxable_value"))
            g3b = parse_amount(fmap.get("gstr3b_outward_taxable_value"))
            if g1 is not None:
                gstr1_vals.append((doc.document_id, g1))
            if g3b is not None:
                gstr3b_vals.append((doc.document_id, g3b))
            ann = parse_amount(fmap.get("annual_turnover"))
            if ann is not None and ann > 0:
                gst_turnovers.append((doc.document_id, ann))
        elif canon == "ITR":
            gr = parse_amount(fmap.get("gross_receipts") or fmap.get("total_income"))
            if gr is not None and gr > 0:
                itr_receipts.append((doc.document_id, gr))
        elif canon in ("PROFIT_AND_LOSS", "FINANCIAL_STATEMENTS"):
            rev = parse_amount(fmap.get("revenue"))
            if rev is not None and rev > 0:
                fs_revenues.append((doc.document_id, rev))

    # Fold in existing Supabase structured tables (read-only)
    if context.existing_gst_returns:
        s1 = sum(parse_amount(r.get("gstr1_outward_taxable_value")) or 0.0 for r in context.existing_gst_returns)
        s3 = sum(parse_amount(r.get("gstr3b_outward_taxable_value")) or 0.0 for r in context.existing_gst_returns)
        if s1 > 0:
            gstr1_vals.append(("SUPABASE_GST_RETURNS", s1))
        if s3 > 0:
            gstr3b_vals.append(("SUPABASE_GST_RETURNS", s3))
            gst_turnovers.append(("SUPABASE_GST_RETURNS", s3))
    if context.existing_itr_records:
        latest = max(
            context.existing_itr_records,
            key=lambda r: str(r.get("financial_year") or ""),
        )
        gr = parse_amount(latest.get("gross_receipts"))
        if gr and gr > 0:
            itr_receipts.append(("SUPABASE_ITR", gr))
    if context.existing_financial_statements:
        latest = max(
            context.existing_financial_statements,
            key=lambda r: str(r.get("financial_year") or ""),
        )
        rev = parse_amount(latest.get("revenue"))
        if rev and rev > 0:
            fs_revenues.append(("SUPABASE_FS", rev))

    # 1. Exact PAN consistency
    if len(pans) >= 2:
        unique_pans = set(pans.values())
        masked_map = {k: mask_pan(v) or "" for k, v in pans.items()}
        if len(unique_pans) == 1:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="PAN Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.PASS,
                    values_by_document=masked_map,
                    explanation="All PAN references (including PAN embedded in GSTIN) match exactly.",
                )
            )
        else:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="PAN Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.FAIL,
                    severity=IssueSeverity.CRITICAL,
                    values_by_document=masked_map,
                    explanation="Conflicting PAN values detected across application documents.",
                )
            )
            issues.append(
                _make_issue_xdoc(
                    counter,
                    rule_id="XDOC_PAN_CONFLICT",
                    category="CROSS_DOCUMENT",
                    severity=IssueSeverity.CRITICAL,
                    field_name="pan_number",
                    expected_value="single consistent PAN",
                    observed_value=f"{len(unique_pans)} distinct PANs",
                    message="Conflicting PAN numbers found across borrower profile / documents.",
                    requires_human_review=True,
                    recommended_action="Halt automated approval and verify entity identity documents.",
                )
            )

    # 2. Exact GSTIN consistency
    if len(gstins) >= 2:
        unique_gstins = set(gstins.values())
        masked_map = {k: mask_gstin(v) or "" for k, v in gstins.items()}
        if len(unique_gstins) == 1:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="GSTIN Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.PASS,
                    values_by_document=masked_map,
                    explanation="All GSTIN values match across documents.",
                )
            )
        else:
            # Multi-state GST registrations sharing same PAN can be ambiguous rather than always fraud
            embedded_pans = {g[2:12] for g in unique_gstins if len(g) == 15}
            if len(embedded_pans) == 1:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="GSTIN Consistency",
                        category="IDENTIFIER",
                        status=CheckStatus.AMBIGUOUS,
                        severity=IssueSeverity.MEDIUM,
                        values_by_document=masked_map,
                        explanation="Multiple GSTINs share the same PAN (possible multi-state/branch registrations).",
                        is_ambiguous=True,
                    )
                )
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=list(gstins.keys()),
                    field_name="gstin",
                    left_val=next(iter(masked_map.values())),
                    right_val=list(masked_map.values())[-1],
                    reason="Different GSTINs detected sharing the same embedded PAN (possible branch/state registration).",
                    hint="Confirm whether both branches belong to the borrowing entity.",
                    severity=IssueSeverity.MEDIUM,
                )
            else:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="GSTIN Consistency",
                        category="IDENTIFIER",
                        status=CheckStatus.FAIL,
                        severity=IssueSeverity.CRITICAL,
                        values_by_document=masked_map,
                        explanation="Conflicting GSTINs belong to different PAN entities.",
                    )
                )
                issues.append(
                    _make_issue_xdoc(
                        counter,
                        rule_id="XDOC_GSTIN_CONFLICT",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.CRITICAL,
                        field_name="gstin",
                        message="Conflicting GSTINs referencing different PANs detected across documents.",
                        requires_human_review=True,
                        recommended_action="Investigate entity ownership discrepancy immediately.",
                    )
                )

    # 3. Udyam consistency
    if len(udyams) >= 2:
        unique_udyams = set(udyams.values())
        checks.append(
            CrossDocumentCheck(
                check_id=next_chk_id(),
                check_name="Udyam Number Consistency",
                category="IDENTIFIER",
                status=CheckStatus.PASS if len(unique_udyams) == 1 else CheckStatus.FAIL,
                severity=None if len(unique_udyams) == 1 else IssueSeverity.HIGH,
                values_by_document=udyams,
                explanation=(
                    "Udyam numbers match consistently."
                    if len(unique_udyams) == 1
                    else "Conflicting Udyam registration numbers detected."
                ),
            )
        )
        if len(unique_udyams) > 1:
            issues.append(
                _make_issue_xdoc(
                    counter,
                    rule_id="XDOC_UDYAM_CONFLICT",
                    category="CROSS_DOCUMENT",
                    severity=IssueSeverity.HIGH,
                    field_name="udyam_number",
                    observed_value=", ".join(sorted(unique_udyams)),
                    message="Conflicting Udyam numbers found across documents.",
                    requires_human_review=True,
                    recommended_action="Verify active Udyam certificate with borrower.",
                )
            )

    # 4. IFSC consistency
    if len(ifscs) >= 2:
        unique_ifscs = set(ifscs.values())
        if len(unique_ifscs) > 1:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="IFSC Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.WARNING,
                    severity=IssueSeverity.MEDIUM,
                    values_by_document=ifscs,
                    explanation="Multiple IFSC codes detected (confirm primary disbursement account).",
                    is_ambiguous=True,
                )
            )
            add_ambiguity(
                category="IDENTIFIER",
                doc_ids=list(ifscs.keys()),
                field_name="ifsc_code",
                left_val=sorted(unique_ifscs)[0],
                right_val=sorted(unique_ifscs)[-1],
                reason="Multiple IFSC codes found across documents; may indicate secondary account or merger update.",
                severity=IssueSeverity.MEDIUM,
            )

    # 5. Fuzzy entity name matching
    if len(entity_names) >= 2:
        items = list(entity_names.items())
        anchor_src, anchor_name = items[0]
        fuzzy_cfg = rules.fuzzy_matching
        for other_src, other_name in items[1:]:
            res = match_names(anchor_name, other_name)
            if res.score >= fuzzy_cfg.auto_pass_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Business Name Match",
                        category="IDENTIFIER",
                        status=CheckStatus.PASS,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_name, other_src: other_name},
                        explanation=f"Names match within auto-pass threshold ({res.score:.1f}% via {res.algorithm}).",
                    )
                )
            elif res.score >= fuzzy_cfg.manual_review_low_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Business Name Match",
                        category="IDENTIFIER",
                        status=CheckStatus.AMBIGUOUS,
                        severity=IssueSeverity.MEDIUM,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_name, other_src: other_name},
                        explanation=(
                            f"Ambiguous entity name similarity ({res.score:.1f}%): "
                            f"'{anchor_name}' vs '{other_name}'."
                        ),
                        is_ambiguous=True,
                    )
                )
                issues.append(
                    _make_issue_xdoc(
                        counter,
                        rule_id="XDOC_NAME_AMBIGUOUS",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.MEDIUM,
                        related_document_ids=[anchor_src, other_src],
                        field_name="legal_name",
                        expected_value=anchor_name,
                        observed_value=other_name,
                        message=f"Business name similarity is in manual-review band ({res.score:.1f}%).",
                        requires_human_review=True,
                        recommended_action="Confirm whether variation is a trade name / abbreviation.",
                    )
                )
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=[anchor_src, other_src],
                    field_name="legal_name",
                    left_val=anchor_name,
                    right_val=other_name,
                    similarity=res.score,
                    reason=f"Fuzzy name match score {res.score:.1f}% falls in ambiguous band "
                    f"[{fuzzy_cfg.manual_review_low_threshold:.0f}, {fuzzy_cfg.auto_pass_threshold:.0f}).",
                    hint=f"Normalized: '{res.normalized_left}' vs '{res.normalized_right}'",
                    severity=IssueSeverity.MEDIUM,
                )
            else:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Business Name Match",
                        category="IDENTIFIER",
                        status=CheckStatus.FAIL,
                        severity=IssueSeverity.HIGH,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_name, other_src: other_name},
                        explanation=(
                            f"Entity name mismatch ({res.score:.1f}%): '{anchor_name}' vs '{other_name}'."
                        ),
                    )
                )
                issues.append(
                    _make_issue_xdoc(
                        counter,
                        rule_id="XDOC_NAME_MISMATCH",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.HIGH,
                        related_document_ids=[anchor_src, other_src],
                        field_name="legal_name",
                        expected_value=anchor_name,
                        observed_value=other_name,
                        message=f"Business name differs sharply across documents ({res.score:.1f}% similarity).",
                        requires_human_review=True,
                        recommended_action="Verify legal name change certificate or reject mismatched document.",
                    )
                )

    # 6. Fuzzy owner / promoter name matching (e.g. PAN vs Aadhaar vs profile)
    if len(owner_names) >= 2:
        items = list(owner_names.items())
        anchor_src, anchor_name = items[0]
        fuzzy_cfg = rules.fuzzy_matching
        for other_src, other_name in items[1:]:
            res = match_names(anchor_name, other_name)
            if res.score >= fuzzy_cfg.auto_pass_threshold:
                status = CheckStatus.PASS
                sev = None
            elif res.score >= fuzzy_cfg.manual_review_low_threshold:
                status = CheckStatus.AMBIGUOUS
                sev = IssueSeverity.MEDIUM
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=[anchor_src, other_src],
                    field_name="owner_name",
                    left_val=anchor_name,
                    right_val=other_name,
                    similarity=res.score,
                    reason=f"Owner name fuzzy match {res.score:.1f}% is ambiguous (initials/middle name/OCR).",
                    severity=IssueSeverity.MEDIUM,
                )
            else:
                status = CheckStatus.FAIL
                sev = IssueSeverity.HIGH
                issues.append(
                    _make_issue_xdoc(
                        counter,
                        rule_id="XDOC_OWNER_NAME_MISMATCH",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.HIGH,
                        related_document_ids=[anchor_src, other_src],
                        field_name="owner_name",
                        expected_value=anchor_name,
                        observed_value=other_name,
                        message=f"Owner/promoter name mismatch ({res.score:.1f}% similarity).",
                        requires_human_review=True,
                        recommended_action="Confirm promoter KYC identity documents.",
                    )
                )
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="Owner/Promoter Name Match",
                    category="IDENTIFIER",
                    status=status,
                    severity=sev,
                    similarity_score=res.score,
                    values_by_document={anchor_src: anchor_name, other_src: other_name},
                    explanation=f"Owner name similarity: {res.score:.1f}%.",
                    is_ambiguous=status == CheckStatus.AMBIGUOUS,
                )
            )

    # 7. Fuzzy address matching
    if len(addresses) >= 2:
        items = list(addresses.items())
        anchor_src, anchor_addr = items[0]
        fuzzy_cfg = rules.fuzzy_matching
        for other_src, other_addr in items[1:]:
            res = match_addresses(anchor_addr, other_addr)
            if res.score >= fuzzy_cfg.address_pass_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Address Match",
                        category="IDENTIFIER",
                        status=CheckStatus.PASS,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_addr, other_src: other_addr},
                        explanation=f"Addresses match within tolerance ({res.score:.1f}%).",
                    )
                )
            elif res.score >= fuzzy_cfg.address_review_low_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Address Match",
                        category="IDENTIFIER",
                        status=CheckStatus.AMBIGUOUS,
                        severity=IssueSeverity.LOW,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_addr, other_src: other_addr},
                        explanation=f"Address similarity in gray zone ({res.score:.1f}%).",
                        is_ambiguous=True,
                    )
                )
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=[anchor_src, other_src],
                    field_name="address",
                    left_val=anchor_addr,
                    right_val=other_addr,
                    similarity=res.score,
                    reason=f"Address fuzzy similarity {res.score:.1f}% may reflect formatting or branch vs HQ address.",
                    severity=IssueSeverity.LOW,
                )
            else:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Address Match",
                        category="IDENTIFIER",
                        status=CheckStatus.WARNING,
                        severity=IssueSeverity.MEDIUM,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_addr, other_src: other_addr},
                        explanation=f"Material address divergence ({res.score:.1f}% similarity).",
                    )
                )
                issues.append(
                    _make_issue_xdoc(
                        counter,
                        rule_id="XDOC_ADDRESS_MISMATCH",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.MEDIUM,
                        related_document_ids=[anchor_src, other_src],
                        field_name="address",
                        expected_value=anchor_addr,
                        observed_value=other_addr,
                        message=f"Addresses differ significantly ({res.score:.1f}% similarity).",
                        requires_human_review=True,
                        recommended_action="Confirm registered office vs operational address proof.",
                    )
                )

    # 8. Financial cross-checks
    tol = rules.financial_tolerances

    def _compare_amounts(
        *,
        name: str,
        rule_id: str,
        field_name: str,
        left_pair: tuple[str, float],
        right_pair: tuple[str, float],
        warn_pct: float,
        fail_pct: float,
    ) -> None:
        l_src, l_val = left_pair
        r_src, r_val = right_pair
        var = _pct_variance(l_val, r_val)
        vals = {l_src: f"{l_val:,.2f}", r_src: f"{r_val:,.2f}"}
        if var <= warn_pct:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name=name,
                    category="FINANCIAL",
                    status=CheckStatus.PASS,
                    variance_pct=var,
                    values_by_document=vals,
                    explanation=f"Variance {var:.2f}% is within acceptable threshold ({warn_pct:.1f}%).",
                )
            )
        elif var <= fail_pct:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name=name,
                    category="FINANCIAL",
                    status=CheckStatus.AMBIGUOUS,
                    severity=IssueSeverity.MEDIUM,
                    variance_pct=var,
                    values_by_document=vals,
                    explanation=f"Moderate variance {var:.2f}% (between {warn_pct:.1f}% and {fail_pct:.1f}%).",
                    is_ambiguous=True,
                )
            )
            issues.append(
                _make_issue_xdoc(
                    counter,
                    rule_id=f"{rule_id}_WARN",
                    category="FINANCIAL_RECONCILIATION",
                    severity=IssueSeverity.MEDIUM,
                    related_document_ids=[l_src, r_src],
                    field_name=field_name,
                    expected_value=f"variance <= {warn_pct:.1f}%",
                    observed_value=f"{var:.2f}%",
                    message=f"{name}: variance of {var:.2f}% requires contextual review.",
                    requires_human_review=True,
                    recommended_action="Reconcile timing differences, non-operating inflows, or GST-exempt sales.",
                )
            )
            add_ambiguity(
                category="FINANCIAL",
                doc_ids=[l_src, r_src],
                field_name=field_name,
                left_val=f"{l_src}={l_val:,.2f}",
                right_val=f"{r_src}={r_val:,.2f}",
                variance_pct=var,
                reason=f"{name} variance {var:.2f}% is in review band ({warn_pct:.1f}%-{fail_pct:.1f}%).",
                hint="Consider timing lags, cash sales, contra entries, or tax-exempt revenue.",
                severity=IssueSeverity.MEDIUM,
            )
        else:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name=name,
                    category="FINANCIAL",
                    status=CheckStatus.FAIL,
                    severity=IssueSeverity.HIGH,
                    variance_pct=var,
                    values_by_document=vals,
                    explanation=f"Material mismatch of {var:.2f}% exceeds fail threshold ({fail_pct:.1f}%).",
                )
            )
            issues.append(
                _make_issue_xdoc(
                    counter,
                    rule_id=f"{rule_id}_FAIL",
                    category="FINANCIAL_RECONCILIATION",
                    severity=IssueSeverity.HIGH,
                    related_document_ids=[l_src, r_src],
                    field_name=field_name,
                    expected_value=f"variance <= {fail_pct:.1f}%",
                    observed_value=f"{var:.2f}%",
                    message=f"{name}: major mismatch ({var:.2f}%) between documents.",
                    requires_human_review=True,
                    recommended_action="Escalate to credit officer and financial analyst for reconciliation.",
                )
            )

    if gstr1_vals and gstr3b_vals:
        _compare_amounts(
            name="GSTR-1 vs GSTR-3B Outward Taxable Value",
            rule_id="FIN_GSTR1_VS_3B",
            field_name="taxable_value",
            left_pair=gstr1_vals[0],
            right_pair=gstr3b_vals[0],
            warn_pct=tol.gstr1_vs_3b_mismatch_warn_pct,
            fail_pct=tol.gstr1_vs_3b_mismatch_fail_pct,
        )

    if gst_turnovers and bank_credits:
        _compare_amounts(
            name="GST Turnover vs Bank Credits",
            rule_id="FIN_GST_VS_BANK",
            field_name="turnover_vs_credits",
            left_pair=gst_turnovers[0],
            right_pair=bank_credits[0],
            warn_pct=tol.gst_vs_bank_mismatch_warn_pct,
            fail_pct=tol.gst_vs_bank_mismatch_fail_pct,
        )

    if gst_turnovers and itr_receipts:
        _compare_amounts(
            name="GST Turnover vs ITR Gross Receipts",
            rule_id="FIN_GST_VS_ITR",
            field_name="turnover_vs_gross_receipts",
            left_pair=gst_turnovers[0],
            right_pair=itr_receipts[0],
            warn_pct=tol.gst_vs_itr_mismatch_warn_pct,
            fail_pct=tol.gst_vs_itr_mismatch_fail_pct,
        )

    if fs_revenues and itr_receipts:
        _compare_amounts(
            name="Financial Statement Revenue vs ITR Gross Receipts",
            rule_id="FIN_FS_VS_ITR",
            field_name="revenue_vs_gross_receipts",
            left_pair=fs_revenues[0],
            right_pair=itr_receipts[0],
            warn_pct=tol.fs_vs_itr_revenue_warn_pct,
            fail_pct=tol.fs_vs_itr_revenue_fail_pct,
        )

    # Loan amount vs turnover sanity check
    req_amt = parse_amount(borrower.requested_amount_inr)
    ann_turnover = parse_amount(borrower.annual_turnover_ttm_inr)
    if req_amt and ann_turnover and ann_turnover > 0:
        ratio = req_amt / ann_turnover
        if ratio > tol.max_loan_to_turnover_ratio_warn:
            issues.append(
                _make_issue_xdoc(
                    counter,
                    rule_id="FIN_LOAN_TO_TURNOVER_HIGH",
                    category="FINANCIAL_SANITY",
                    severity=IssueSeverity.LOW,
                    field_name="requested_amount_inr",
                    expected_value=f"<= {tol.max_loan_to_turnover_ratio_warn:.2f}x turnover",
                    observed_value=f"{ratio:.2f}x turnover",
                    message=f"Requested loan amount is {ratio:.2f}x declared annual turnover.",
                    recommended_action="Flag for Financial Analysis Agent affordability check.",
                )
            )

    return checks, issues, ambiguous, review_items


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
