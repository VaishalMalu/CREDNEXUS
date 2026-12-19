"""Tests for missing pages, duplicates, OCR confidence, classification, and completeness."""

from __future__ import annotations

from agents.doc_verify.schemas.input import (
    ApplicationContext,
    BorrowerProfile,
    DocumentRecord,
    ExtractedFieldRecord,
)
from agents.doc_verify.schemas.rules import IssueSeverity, ValidationRuleSet
from agents.doc_verify.validators.completeness import run_completeness_checks
from agents.doc_verify.validators.quality_validators import run_quality_checks


def test_missing_pages_duplicates_ocr_and_classification(rules: ValidationRuleSet):
    docs = [
        DocumentRecord(
            document_id="D1",
            application_id="APP1",
            borrower_id="B1",
            doc_type="BANK_STATEMENT",
            detected_doc_type="BANK_STATEMENT",
            page_count=4,
            observed_pages=[1, 2, 4],  # missing page 3
            ocr_confidence=0.45,  # critical low OCR
            sha256="dup_hash",
            extracted_fields=[
                ExtractedFieldRecord(
                    field_name="ifsc_code",
                    field_value="HDFC0001234",
                    source_page=1,
                    confidence=0.50,
                )
            ],
        ),
        DocumentRecord(
            document_id="D2",
            application_id="APP1",
            borrower_id="B1",
            doc_type="PAN",
            detected_doc_type="GST_REGISTRATION",  # mismatch!
            sha256="dup_hash",  # exact duplicate of D1!
            ocr_confidence=0.90,
        ),
        DocumentRecord(
            document_id="D3",
            application_id="APP1",
            borrower_id="B1",
            doc_type="ITR",
            raw_text_preview="Income Tax Return Assessment Year 2025-26 Page 1 of 3",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.88,
            sha256="unique_3",
        ),
    ]
    c = [0]
    issues, reviews, summaries = run_quality_checks(docs, rules, c)
    rule_ids = {i.rule_id for i in issues}

    assert "QUAL_MISSING_PAGES" in rule_ids
    assert summaries["D1"].missing_pages == [3]
    assert summaries["D3"].missing_pages == [2, 3]
    assert "QUAL_DUPLICATE_SHA256" in rule_ids
    assert summaries["D2"].is_duplicate is True
    assert "QUAL_OCR_CRITICAL" in rule_ids
    assert "QUAL_FIELD_OCR_LOW" in rule_ids
    assert "CLS_TYPE_MISMATCH" in rule_ids
    assert any(r.severity == IssueSeverity.CRITICAL for r in reviews)


def test_high_turnover_pvt_ltd_completeness(rules: ValidationRuleSet):
    ctx = ApplicationContext(
        application_id="APP_HIGH",
        borrower=BorrowerProfile(
            borrower_id="B_HIGH",
            business_name="Apex Auto Components Pvt Ltd",
            constitution="Private Limited",
            annual_turnover_ttm_inr=120_000_000.0,  # > 7.5 Cr
        ),
        documents=[
            DocumentRecord(
                document_id="D_PAN",
                application_id="APP_HIGH",
                borrower_id="B_HIGH",
                doc_type="PAN",
                extracted_payload={"pan_number": "AABCA1234F"},  # missing 'name'
            )
        ],
    )
    c = [0]
    _, _, summaries = run_quality_checks(ctx.documents, rules, c)
    comp, issues = run_completeness_checks(ctx, rules, summaries, c)
    assert comp.turnover_bracket == "GT_7_5_CR"
    assert "MOA_AOA" in comp.missing_categories
    assert "BOARD_RESOLUTION" in comp.missing_categories
    assert "AUDITOR_DIRECTOR_REPORT" in comp.missing_categories
    assert "FINANCIAL_PROJECTIONS" in comp.missing_categories
    assert "BANK_STATEMENT" in comp.blocking_missing_categories
    assert any(i.rule_id == "REQ_MANDATORY_FIELDS_MISSING" for i in issues)
