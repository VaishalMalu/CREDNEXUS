"""Unit tests for PaddleOCR-VL-1.6 Document Intelligence Engine."""

from __future__ import annotations

from pathlib import Path

from crednexus.modules.document_intelligence.application.services.document_classifier import (
    classify_document,
)
from crednexus.modules.document_intelligence.application.services.document_extractors import (
    extract_aadhaar,
    extract_bank_statement,
    extract_gst_registration,
    extract_pan,
    extract_udyam,
)
from crednexus.modules.document_intelligence.application.services.document_validator import (
    validate_aadhaar,
    validate_bank_statement,
    validate_gstin,
    validate_pan,
    validate_udyam,
)
from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
    OCRPageResult,
    PaddleOCRVLAdapter,
)
from crednexus.modules.document_intelligence.domain.document_schemas import ValidationStatus


def _mock_ocr_result(text: str, page_number: int = 1) -> OCRDocumentResult:
    return OCRDocumentResult(
        success=True,
        ocr_engine="paddleocr_vl",
        model_version="v1.6",
        processing_time_ms=12.5,
        page_count=1,
        pages=[
            OCRPageResult(
                page_number=page_number,
                text=text,
                blocks=[OCRBlock(text=text, block_type="text", bbox=[0, 0, 100, 100], confidence=None)],
            )
        ],
    )


def test_adapter_returns_failure_for_missing_file() -> None:
    adapter = PaddleOCRVLAdapter()
    res = adapter.predict_file(Path("nonexistent_file_12345.pdf"))
    assert res.success is False
    assert res.error_message is not None


def test_adapter_returns_failure_for_unsupported_extension(tmp_path: Path) -> None:
    f = tmp_path / "test.exe"
    f.write_bytes(b"MZ")
    adapter = PaddleOCRVLAdapter()
    res = adapter.predict_file(f)
    assert res.success is False
    assert "Unsupported" in (res.error_message or "")


def test_classification_and_mismatch_detection() -> None:
    res = classify_document(
        full_text="INCOME TAX DEPARTMENT GOVT. OF INDIA Permanent Account Number ABCDE1234F",
        user_selected_doc_type="BANK_STATEMENT",
    )
    assert res.detected_doc_type == "PAN"
    assert res.type_mismatch is True
    assert res.classification_status == "CLASSIFIED"


def test_pan_extraction_and_validation() -> None:
    ocr = _mock_ocr_result("Permanent Account Number Card\nName: RAJESH KUMAR\nABCDE1234F\nDOB: 01/01/1985")
    model, evidences = extract_pan(ocr, document_id="DOC_1", file_checksum="abc123")
    assert model.pan_number == "ABCDE1234F"
    assert model.pan_masked == "AB****4F"
    assert evidences[0].page_number == 1
    assert evidences[0].field_confidence is None  # Never manufactured
    vals = validate_pan(model)
    assert vals[0].status == ValidationStatus.PASS
    assert vals[1].status == ValidationStatus.NOT_VERIFIED


def test_aadhaar_masking() -> None:
    ocr = _mock_ocr_result("Unique Identification Authority of India\nName: SITA DEVI\n1234 5678 9012")
    model, evidences = extract_aadhaar(ocr, document_id="DOC_2", file_checksum="def456")
    assert model.aadhaar_masked == "XXXX-XXXX-9012"
    assert "1234 5678 9012" not in (evidences[0].original_text or "")
    vals = validate_aadhaar(model)
    assert vals[0].status == ValidationStatus.PASS


def test_gst_and_udyam_extraction_and_validation() -> None:
    gst_ocr = _mock_ocr_result("Certificate of Registration\nGSTIN: 27ABCDE1234F1Z5\nLegal Name: ACME TRADERS")
    gst_model, _ = extract_gst_registration(gst_ocr, document_id="DOC_3", file_checksum="ghi")
    assert gst_model.gstin == "27ABCDE1234F1Z5"
    gst_vals = validate_gstin(gst_model, expected_pan="ABCDE1234F")
    assert gst_vals[0].status == ValidationStatus.PASS
    assert gst_vals[1].status == ValidationStatus.PASS

    udyam_ocr = _mock_ocr_result("Udyam Registration Certificate\nUDYAM-MH-01-0012345\nName of Enterprise: ACME")
    udyam_model, _ = extract_udyam(udyam_ocr, document_id="DOC_4", file_checksum="jkl")
    assert udyam_model.udyam_number == "UDYAM-MH-01-0012345"
    assert validate_udyam(udyam_model)[0].status == ValidationStatus.PASS


def test_bank_statement_balance_continuity() -> None:
    text = (
        "Statement of Account\nIFSC: HDFC0001234\nOpening Balance: 10000.00\n"
        "01/04/2025 NEFT SALARY 0.00 5000.00 15000.00\n"
        "02/04/2025 ATM WITHDRAWAL 2000.00 0.00 13000.00\n"
        "Closing Balance: 13000.00"
    )
    ocr = _mock_ocr_result(text)
    stmt, _ = extract_bank_statement(ocr, document_id="DOC_5", file_checksum="mno")
    assert stmt.ifsc_code == "HDFC0001234"
    assert len(stmt.transactions) == 2
    vals = validate_bank_statement(stmt)
    assert any(v.rule_id == "BANK_BAL_CONTINUITY_03" and v.status == ValidationStatus.PASS for v in vals)


def test_aadhaar_father_name_never_maps_to_address() -> None:
    ocr = _mock_ocr_result("Unique Identification Authority of India\nName: Vaishal M\nS/O: Karthikeyan,\nDOB: 01/05/2006\n1234 5678 9012")
    model, _ = extract_aadhaar(ocr, document_id="DOC_6", file_checksum="pqr")
    assert model.father_name == "Karthikeyan"
    assert model.address is None
    assert model.aadhaar_masked is not None and model.aadhaar_masked.startswith("XXXX-XXXX-")


def test_aadhaar_valid_address_extracts_separately() -> None:
    ocr = _mock_ocr_result("Unique Identification Authority of India\nName: Vaishal M\nS/O: Karthikeyan\nAddress: 12 Gandhi Road, Chennai, Tamil Nadu 600001\n1234 5678 8443")
    model, _ = extract_aadhaar(ocr, document_id="DOC_7", file_checksum="stu")
    assert model.father_name == "Karthikeyan"
    assert model.address == "12 Gandhi Road, Chennai, Tamil Nadu 600001"


def test_pan_father_name_extraction() -> None:
    ocr = _mock_ocr_result("Permanent Account Number Card\nName: RAJESH KUMAR\nFather's Name: SURESH KUMAR\nABCDE1234F\nDOB: 01/01/1985")
    model, _ = extract_pan(ocr, document_id="DOC_8", file_checksum="vwx")
    assert "RAJESH KUMAR" in (model.name or "")
    assert model.father_name == "SURESH KUMAR"
