"""Deterministic Validators for Extracted MSME Documents."""

from __future__ import annotations

import re

from crednexus.modules.document_intelligence.domain.document_schemas import (
    AadhaarCardExtraction,
    BankStatementExtraction,
    GstRegistrationExtraction,
    PanCardExtraction,
    UdyamRegistrationExtraction,
    ValidationResultItem,
    ValidationStatus,
)

PAN_PATTERN = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
GSTIN_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UDYAM_PATTERN = re.compile(r"^UDYAM-[A-Z]{2}-\d{2}-\d{7}$")


def validate_pan(pan_doc: PanCardExtraction) -> list[ValidationResultItem]:
    results: list[ValidationResultItem] = []
    if not pan_doc.pan_number:
        results.append(
            ValidationResultItem(
                rule_id="PAN_FORMAT_01",
                status=ValidationStatus.FAIL,
                explanation="PAN number is missing from extracted document.",
                field_name="pan_number",
            )
        )
        return results

    if PAN_PATTERN.match(pan_doc.pan_number):
        results.append(
            ValidationResultItem(
                rule_id="PAN_FORMAT_01",
                status=ValidationStatus.PASS,
                explanation="PAN format matches 10-character Indian PAN structure.",
                field_name="pan_number",
            )
        )
    else:
        results.append(
            ValidationResultItem(
                rule_id="PAN_FORMAT_01",
                status=ValidationStatus.FAIL,
                explanation="PAN format is invalid.",
                field_name="pan_number",
            )
        )

    results.append(
        ValidationResultItem(
            rule_id="PAN_OFFICIAL_VERIFY_02",
            status=ValidationStatus.NOT_VERIFIED,
            explanation="Official NSDL/Income Tax PAN verification not performed (no external integration configured).",
            field_name="pan_number",
        )
    )
    return results


def validate_aadhaar(aadhaar_doc: AadhaarCardExtraction) -> list[ValidationResultItem]:
    if not aadhaar_doc.aadhaar_masked:
        return [
            ValidationResultItem(
                rule_id="AADHAAR_MASKED_01",
                status=ValidationStatus.FAIL,
                explanation="Masked Aadhaar number could not be extracted.",
                field_name="aadhaar_masked",
            )
        ]
    return [
        ValidationResultItem(
            rule_id="AADHAAR_MASKED_01",
            status=ValidationStatus.PASS,
            explanation="Aadhaar extracted in masked format only.",
            field_name="aadhaar_masked",
        ),
        ValidationResultItem(
            rule_id="AADHAAR_UIDAI_02",
            status=ValidationStatus.NOT_VERIFIED,
            explanation="UIDAI Aadhaar authentication not performed.",
            field_name="aadhaar_masked",
        ),
    ]


def validate_gstin(gst_doc: GstRegistrationExtraction, *, expected_pan: str | None = None) -> list[ValidationResultItem]:
    results: list[ValidationResultItem] = []
    if not gst_doc.gstin:
        return [
            ValidationResultItem(
                rule_id="GSTIN_FORMAT_01",
                status=ValidationStatus.FAIL,
                explanation="GSTIN is missing.",
                field_name="gstin",
            )
        ]
    if GSTIN_PATTERN.match(gst_doc.gstin):
        results.append(
            ValidationResultItem(
                rule_id="GSTIN_FORMAT_01",
                status=ValidationStatus.PASS,
                explanation="GSTIN matches 15-character structural format.",
                field_name="gstin",
            )
        )
        if expected_pan and len(expected_pan) == 10:
            embedded_pan = gst_doc.gstin[2:12]
            if embedded_pan == expected_pan:
                results.append(
                    ValidationResultItem(
                        rule_id="GSTIN_PAN_MATCH_02",
                        status=ValidationStatus.PASS,
                        explanation="PAN embedded in GSTIN matches borrower PAN.",
                        field_name="gstin",
                    )
                )
            else:
                results.append(
                    ValidationResultItem(
                        rule_id="GSTIN_PAN_MATCH_02",
                        status=ValidationStatus.FAIL,
                        explanation="PAN embedded in GSTIN does not match borrower PAN.",
                        field_name="gstin",
                    )
                )
    else:
        results.append(
            ValidationResultItem(
                rule_id="GSTIN_FORMAT_01",
                status=ValidationStatus.FAIL,
                explanation="GSTIN format is invalid.",
                field_name="gstin",
            )
        )
    results.append(
        ValidationResultItem(
            rule_id="GSTIN_PORTAL_03",
            status=ValidationStatus.NOT_VERIFIED,
            explanation="Live GST portal verification not performed.",
            field_name="gstin",
        )
    )
    return results


def validate_udyam(udyam_doc: UdyamRegistrationExtraction) -> list[ValidationResultItem]:
    if not udyam_doc.udyam_number:
        return [
            ValidationResultItem(
                rule_id="UDYAM_FORMAT_01",
                status=ValidationStatus.FAIL,
                explanation="Udyam registration number is missing.",
                field_name="udyam_number",
            )
        ]
    status = ValidationStatus.PASS if UDYAM_PATTERN.match(udyam_doc.udyam_number) else ValidationStatus.FAIL
    return [
        ValidationResultItem(
            rule_id="UDYAM_FORMAT_01",
            status=status,
            explanation="Udyam identifier format check.",
            field_name="udyam_number",
        ),
        ValidationResultItem(
            rule_id="UDYAM_PORTAL_02",
            status=ValidationStatus.NOT_VERIFIED,
            explanation="Official Udyam portal verification not performed.",
            field_name="udyam_number",
        ),
    ]


def validate_bank_statement(stmt: BankStatementExtraction) -> list[ValidationResultItem]:
    results: list[ValidationResultItem] = []
    if stmt.opening_balance is None or stmt.closing_balance is None:
        results.append(
            ValidationResultItem(
                rule_id="BANK_BAL_PRESENCE_01",
                status=ValidationStatus.WARNING,
                explanation="Opening or closing balance is missing.",
            )
        )

    if not stmt.transactions:
        results.append(
            ValidationResultItem(
                rule_id="BANK_TXN_ROWS_02",
                status=ValidationStatus.WARNING,
                explanation="No transaction rows were extracted from the bank statement.",
            )
        )
        return results

    # Check balance continuity across sequential transactions
    discontinuities = 0
    seen_keys: set[tuple[str | None, str, float, float, float | None]] = set()
    duplicates = 0
    prev_bal = stmt.opening_balance

    for txn in stmt.transactions:
        key = (txn.txn_date, txn.narration, txn.debit, txn.credit, txn.balance)
        if key in seen_keys:
            duplicates += 1
        seen_keys.add(key)

        if prev_bal is not None and txn.balance is not None:
            expected = round(prev_bal - txn.debit + txn.credit, 2)
            if abs(expected - txn.balance) > 0.05:
                discontinuities += 1
        if txn.balance is not None:
            prev_bal = txn.balance

    results.append(
        ValidationResultItem(
            rule_id="BANK_BAL_CONTINUITY_03",
            status=ValidationStatus.PASS if discontinuities == 0 else ValidationStatus.FAIL,
            explanation=(
                "All transaction balances are continuous."
                if discontinuities == 0
                else f"Detected {discontinuities} balance continuity mismatch(es)."
            ),
        )
    )
    if duplicates > 0:
        results.append(
            ValidationResultItem(
                rule_id="BANK_DUPLICATE_TXN_04",
                status=ValidationStatus.WARNING,
                explanation=f"Detected {duplicates} potential duplicate transaction row(s).",
            )
        )
    return results
