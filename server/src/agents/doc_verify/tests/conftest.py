"""Shared pytest fixtures with synthetic Indian MSME underwriting data."""

from __future__ import annotations

import pytest

from agents.doc_verify.config import load_validation_rules
from agents.doc_verify.schemas.input import (
    ApplicationContext,
    BorrowerProfile,
    DocumentRecord,
    ExtractedFieldRecord,
)
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.validators.format_validators import compute_gstin_checksum
from config.settings import PlatformSettings


def make_valid_gstin(state_code: str = "33", pan: str = "AABCS1234F", entity: str = "1") -> str:
    prefix = f"{state_code}{pan}{entity}Z"
    return f"{prefix}{compute_gstin_checksum(prefix)}"


@pytest.fixture
def rules() -> ValidationRuleSet:
    return load_validation_rules()


@pytest.fixture
def settings() -> PlatformSettings:
    return PlatformSettings(
        app_env="test",
        DOC_VERIFY_LLM_PROVIDER="deterministic_only",
        DOC_VERIFY_ENABLE_LLM_REASONING=True,
        DOC_VERIFY_IDEMPOTENCY_ENABLED=True,
    )


@pytest.fixture
def clean_application() -> ApplicationContext:
    pan = "AABCP1234F"
    gstin = make_valid_gstin("33", pan)
    udyam = "UDYAM-TN-02-0012345"
    borrower = BorrowerProfile(
        borrower_id="BRW_1001",
        business_name="Sri Murugan Precision Works",
        legal_name="Sri Murugan Precision Works",
        constitution="Proprietorship",
        owner_name="Karthik Raman",
        pan_number=pan,
        gstin=gstin,
        udyam_number=udyam,
        ifsc_code="HDFC0001234",
        state="Tamil Nadu",
        district="Chennai",
        pin_code="600032",
        registered_address="12 Industrial Estate Road, Guindy, Chennai",
        business_address="12 Industrial Estate Road, Guindy, Chennai",
        incorporation_date="2019-04-10",
        annual_turnover_ttm_inr=12_000_000.0,
        requested_amount_inr=2_500_000.0,
        requested_tenure_months=36,
        application_date="2026-12-01",
        kyc_overall_status="VERIFIED",
    )
    docs = [
        DocumentRecord(
            document_id="DOC_PAN_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="PAN",
            detected_doc_type="PAN",
            file_name="pan_card.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.96,
            sha256="a" * 64,
            extracted_payload={"pan_number": pan, "name": "Karthik Raman"},
            extracted_fields=[
                ExtractedFieldRecord(field_name="pan_number", field_value=pan, source_page=1, confidence=0.97),
                ExtractedFieldRecord(field_name="name", field_value="Karthik Raman", source_page=1, confidence=0.95),
            ],
        ),
        DocumentRecord(
            document_id="DOC_AAD_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="AADHAAR",
            detected_doc_type="AADHAAR",
            file_name="aadhaar_masked.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.94,
            sha256="b" * 64,
            extracted_payload={
                "aadhaar_masked": "XXXX-XXXX-4321",
                "name": "Karthik Raman",
                "address": "12 Indl Estate Rd, Guindy, Chennai",
            },
        ),
        DocumentRecord(
            document_id="DOC_GST_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="GST_REGISTRATION",
            detected_doc_type="GST_REGISTRATION",
            file_name="gst_certificate.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.95,
            sha256="c" * 64,
            extracted_payload={
                "gstin": gstin,
                "legal_name": "Sri Murugan Precision Works",
                "registration_date": "2019-06-01",
                "date_of_incorporation": "2019-04-10",
                "principal_place_of_business": "12 Industrial Estate Road, Guindy, Chennai",
            },
        ),
        DocumentRecord(
            document_id="DOC_UDY_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="UDYAM_CERT",
            detected_doc_type="UDYAM_CERT",
            file_name="udyam_cert.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.93,
            sha256="d" * 64,
            extracted_payload={
                "udyam_number": udyam,
                "enterprise_name": "M/s Sri Murugan Precision Works",
                "registration_date": "2021-01-15",
            },
        ),
        DocumentRecord(
            document_id="DOC_BNK_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="BANK_STATEMENT",
            detected_doc_type="BANK_STATEMENT",
            file_name="bank_statement_12m.pdf",
            page_count=2,
            observed_pages=[1, 2],
            ocr_confidence=0.92,
            sha256="e" * 64,
            extracted_payload={
                "bank_name": "HDFC Bank",
                "account_holder_name": "Sri Murugan Precision Works",
                "ifsc_code": "HDFC0001234",
                "opening_balance": 100000.0,
                "closing_balance": 145000.0,
                "annualised_credits": 12_100_000.0,
                "transactions": [
                    {"txn_date": "2026-11-01", "debit": 0.0, "credit": 60000.0, "balance": 160000.0},
                    {"txn_date": "2026-11-05", "debit": 15000.0, "credit": 0.0, "balance": 145000.0},
                ],
            },
        ),
        DocumentRecord(
            document_id="DOC_ITR_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="ITR",
            detected_doc_type="ITR",
            file_name="itr_ay2526.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.94,
            sha256="f" * 64,
            extracted_payload={
                "pan_number": pan,
                "assessment_year": "2025-26",
                "gross_receipts": 11_800_000.0,
            },
        ),
        DocumentRecord(
            document_id="DOC_BS_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="BALANCE_SHEET",
            detected_doc_type="BALANCE_SHEET",
            file_name="balance_sheet.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.91,
            sha256="1" * 64,
            extracted_payload={
                "reporting_period": "FY2024-25",
                "total_assets": 5_000_000.0,
                "total_liabilities": 3_000_000.0,
                "equity": 2_000_000.0,
            },
        ),
        DocumentRecord(
            document_id="DOC_PL_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="PROFIT_AND_LOSS",
            detected_doc_type="PROFIT_AND_LOSS",
            file_name="profit_loss.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.91,
            sha256="2" * 64,
            extracted_payload={
                "reporting_period": "FY2024-25",
                "revenue": 11_900_000.0,
                "net_profit": 1_250_000.0,
            },
        ),
        DocumentRecord(
            document_id="DOC_PROP_1",
            application_id="APP_CLEAN_001",
            borrower_id="BRW_1001",
            doc_type="PROPRIETORSHIP_DECLARATION",
            detected_doc_type="PROPRIETORSHIP_DECLARATION",
            file_name="proprietorship_decl.pdf",
            page_count=1,
            observed_pages=[1],
            ocr_confidence=0.92,
            sha256="3" * 64,
            extracted_payload={"business_name": "Sri Murugan Precision Works"},
        ),
    ]
    return ApplicationContext(
        application_id="APP_CLEAN_001",
        borrower=borrower,
        documents=docs,
        existing_gst_returns=[
            {
                "tax_period": "2025-26",
                "gstr1_outward_taxable_value": 12_000_000.0,
                "gstr3b_outward_taxable_value": 11_950_000.0,
            }
        ],
    )
