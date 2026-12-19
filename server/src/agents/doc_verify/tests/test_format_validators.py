"""Unit tests for Indian identifier, date, and financial amount validators."""

from __future__ import annotations

from datetime import date

from agents.doc_verify.schemas.rules import IssueSeverity, ValidationRuleSet
from agents.doc_verify.validators.format_validators import (
    compute_gstin_checksum,
    parse_amount,
    parse_date,
    validate_aadhaar_value,
    validate_document_dates_and_amounts,
    validate_gstin_value,
    validate_ifsc_value,
    validate_pan_value,
    validate_udyam_value,
)


def test_pan_validation():
    c = [0]
    assert validate_pan_value("AABCP1234F", document_id="D1", counter=c) == []

    bad = validate_pan_value("INVALID12", document_id="D1", counter=c)
    assert any(i.rule_id == "FMT_PAN_INVALID" and i.severity == IssueSeverity.CRITICAL for i in bad)

    bad_ent = validate_pan_value("AABZP1234F", document_id="D1", counter=c)
    assert any(i.rule_id == "FMT_PAN_ENTITY_CODE" for i in bad_ent)

    assert validate_pan_value("XXXXX1234F", document_id="D1", counter=c, allow_masked=True) == []


def test_gstin_checksum_and_pan_binding():
    pan = "AABCP1234F"
    prefix = f"33{pan}1Z"
    valid_gstin = f"{prefix}{compute_gstin_checksum(prefix)}"
    c = [0]
    assert validate_gstin_value(valid_gstin, document_id="D1", counter=c, expected_pan=pan) == []

    # Flip checksum character
    wrong_char = "0" if valid_gstin[-1] != "0" else "1"
    bad_chk = validate_gstin_value(prefix + wrong_char, document_id="D1", counter=c)
    assert any(i.rule_id == "FMT_GSTIN_CHECKSUM" and i.severity == IssueSeverity.CRITICAL for i in bad_chk)

    # Wrong state code
    bad_state_prefix = f"98{pan}1Z"
    bad_state = validate_gstin_value(
        bad_state_prefix + compute_gstin_checksum(bad_state_prefix), document_id="D1", counter=c
    )
    assert any(i.rule_id == "FMT_GSTIN_STATE_CODE" for i in bad_state)

    # Embedded PAN mismatch
    mismatch = validate_gstin_value(valid_gstin, document_id="D1", counter=c, expected_pan="AACCC9999K")
    assert any(i.rule_id == "XDOC_GSTIN_PAN_MISMATCH" and i.severity == IssueSeverity.CRITICAL for i in mismatch)


def test_ifsc_udyam_aadhaar():
    c = [0]
    assert validate_ifsc_value("SBIN0001234", document_id="D1", counter=c) == []
    assert validate_ifsc_value("SBIN1001234", document_id="D1", counter=c)[0].rule_id == "FMT_IFSC_INVALID"

    assert validate_udyam_value("UDYAM-TN-02-0012345", document_id="D1", counter=c) == []
    assert validate_udyam_value("UDYAM-1234", document_id="D1", counter=c)[0].rule_id == "FMT_UDYAM_INVALID"

    assert validate_aadhaar_value("XXXX-XXXX-4321", document_id="D1", counter=c) == []
    raw_iss = validate_aadhaar_value("1234 5678 9012", document_id="D1", counter=c)
    assert raw_iss[0].rule_id == "SEC_UNMASKED_AADHAAR"


def test_dates_and_financial_equations(rules: ValidationRuleSet):
    assert parse_date("15-08-2024") == date(2024, 8, 15)
    assert parse_date("2024-08-15T10:20:30Z") == date(2024, 8, 15)
    assert parse_amount("₹12,50,000.50") == 1250000.50
    assert parse_amount("(4,500)") == -4500.0

    c = [0]
    issues = validate_document_dates_and_amounts(
        document_id="D_BS",
        doc_type="BALANCE_SHEET",
        fields={
            "incorporation_date": "2022-05-01",
            "registration_date": "2021-01-01",  # precedes incorporation!
            "expiry_date": "2020-01-01",  # expired!
            "filing_date": "2035-01-01",  # future!
            "revenue": -5000.0,  # negative revenue!
            "total_assets": 1000000.0,
            "total_liabilities": 600000.0,
            "equity": 100000.0,  # imbalanced!
        },
        rules=rules,
        counter=c,
        reference_date=date(2026, 12, 19),
    )
    rule_ids = {i.rule_id for i in issues}
    assert "DATE_ORDER_INVALID" in rule_ids
    assert "FMT_DOCUMENT_EXPIRED" in rule_ids
    assert "FMT_DATE_FUTURE" in rule_ids
    assert "FMT_AMOUNT_NEGATIVE" in rule_ids
    assert "FIN_BALANCE_SHEET_IMBALANCE" in rule_ids


def test_bank_balance_continuity_failure(rules: ValidationRuleSet):
    c = [0]
    issues = validate_document_dates_and_amounts(
        document_id="D_BNK",
        doc_type="BANK_STATEMENT",
        fields={
            "opening_balance": 10000.0,
            "transactions": [
                {"debit": 2000.0, "credit": 0.0, "balance": 8000.0},
                {"debit": 1000.0, "credit": 0.0, "balance": 9999.0},  # discontinuity!
            ],
        },
        rules=rules,
        counter=c,
    )
    assert any(i.rule_id == "FIN_BANK_BALANCE_DISCONTINUITY" and i.severity == IssueSeverity.CRITICAL for i in issues)
