"""Ground-truth generalization & field-level accuracy evaluation suite (synthetic/masked data only)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from crednexus.modules.document_intelligence.application.services.document_extractors import (
    extract_aadhaar,
    extract_bank_statement,
    extract_pan,
    extract_udyam,
)
from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
    OCRPageResult,
)


@dataclass(frozen=True)
class GroundTruthCase:
    doc_type: str
    text: str
    expected: dict[str, Any]
    tables: list[dict[str, Any]] | None = None


def _make_ocr(text: str, tables: list[dict[str, Any]] | None = None) -> OCRDocumentResult:
    return OCRDocumentResult(
        success=True,
        ocr_engine="docling",
        model_version="ingestion-v2",
        processing_time_ms=10.0,
        page_count=1,
        pages=[
            OCRPageResult(
                page_number=1,
                text=text,
                blocks=[OCRBlock(text=text, confidence=0.92)],
                tables=tables or [],
            )
        ],
    )


def _score_fields(expected: dict[str, Any], actual: dict[str, Any]) -> tuple[int, int, int]:
    """Return (tp, fp, fn) for field-level exact match."""
    tp = fp = fn = 0
    for k, exp_v in expected.items():
        act_v = actual.get(k)
        if exp_v is None and act_v is None:
            continue
        if exp_v is not None and act_v == exp_v:
            tp += 1
        elif exp_v is not None and act_v is None:
            fn += 1
        else:
            fp += 1
    return tp, fp, fn


def test_pan_reverse_side_does_not_extract_instructions_as_name() -> None:
    text = (
        "INCOME TAX DEPARTMENT\nGOVT. OF INDIA\nPermanent Account Number\nABCDE1234F\n"
        "Name\nPRIYA SHARMA\nDate of Birth\n14/08/1992\n"
        "If this card is lost / someone's lost card is found.\nplease inform / return to:\n"
        "Joint Director (Systems)-1, PAN Module"
    )
    model, _ = extract_pan(_make_ocr(text), document_id="SYN_PAN_1", file_checksum="sha_pan_1")
    assert model.pan_number == "ABCDE1234F"
    assert model.name == "PRIYA SHARMA"
    assert "please inform" not in (model.name or "").lower()


def test_aadhaar_generalization_across_people() -> None:
    cases = [
        GroundTruthCase(
            doc_type="AADHAAR",
            text="To\nANITA DESAI\nD/O Rajesh Desai\nDOB: 12/03/1988\nFEMALE\n1234 5678 9012\nAddress: 42 MG Road, Pune, Maharashtra\nPIN: 411001",
            expected={"aadhaar_masked": "XXXX-XXXX-9012", "name": "ANITA DESAI", "gender": "Female", "date_or_year_of_birth": "12/03/1988"},
        ),
        GroundTruthCase(
            doc_type="AADHAAR",
            text="To\nMOHAMMEDALI KHAN\nS/O Yusuf Khan\nYOB: 1982\nMALE\n9876 5432 1098\nAddress: 10 Park Street, Kolkata\nPIN: 700016",
            expected={"aadhaar_masked": "XXXX-XXXX-1098", "name": "MOHAMMEDALI KHAN", "gender": "Male", "date_or_year_of_birth": "1982"},
        ),
    ]
    for idx, case in enumerate(cases):
        m, _ = extract_aadhaar(_make_ocr(case.text), document_id=f"AAD_{idx}", file_checksum=f"s_{idx}")
        tp, fp, fn = _score_fields(case.expected, m.model_dump())
        assert fp == 0 and fn == 0 and tp == len(case.expected)


def test_udyam_generalization() -> None:
    text = (
        "UDYAM REGISTRATION CERTIFICATE\n"
        "UDYAM REGISTRATION NUMBER: UDYAM-MH-26-0123456\n"
        "NAME OF ENTERPRISE: BHARAT PRECISION WORKS\n"
        "TYPE OF ENTERPRISE: Small\n"
        "MAJOR ACTIVITY: MANUFACTURING\n"
    )
    m, _ = extract_udyam(_make_ocr(text), document_id="SYN_UDY_1", file_checksum="sha_udy_1")
    assert m.udyam_number == "UDYAM-MH-26-0123456"


def test_bank_statement_structured_tables_different_column_orders() -> None:
    # Bank A: Date | Narration | Debit | Credit | Balance
    tbl_a = [
        {
            "rows": [
                ["Date", "Narration", "Debit", "Credit", "Balance"],
                ["01/04/2025", "UPI/CR/1001", "", "25,000.00", "1,25,000.00"],
                ["02/04/2025", "NEFT/DR/2002", "10,000.00", "", "1,15,000.00"],
            ]
        }
    ]
    m_a, _ = extract_bank_statement(
        _make_ocr("Statement of Account\nOpening Balance: 100000.00\nClosing Balance: 115000.00", tables=tbl_a),
        document_id="BNK_A",
        file_checksum="sa",
    )
    assert len(m_a.transactions) == 2
    assert m_a.transactions[0].credit == 25000.0
    assert m_a.transactions[1].debit == 10000.0

    # Bank B (swapped Debit/Credit order): Txn Date | Particulars | Deposit | Withdrawal | Closing Balance
    tbl_b = [
        {
            "rows": [
                ["Txn Date", "Particulars", "Deposit", "Withdrawal", "Closing Balance"],
                ["05/04/2025", "IMPS/IN/99", "50,000.00", "", "1,50,000.00"],
                ["06/04/2025", "ATM/WDL/12", "", "5,000.00", "1,45,000.00"],
            ]
        }
    ]
    m_b, _ = extract_bank_statement(
        _make_ocr("Statement of Account\nOpening Balance: 100000.00\nClosing Balance: 145000.00", tables=tbl_b),
        document_id="BNK_B",
        file_checksum="sb",
    )
    assert len(m_b.transactions) == 2
    assert m_b.transactions[0].credit == 50000.0
    assert m_b.transactions[1].debit == 5000.0
    # Reconciliation check: Opening + Credits - Debits == Closing
    reconciled = 100000.0 + sum(t.credit for t in m_b.transactions) - sum(t.debit for t in m_b.transactions)
    assert reconciled == 145000.0
