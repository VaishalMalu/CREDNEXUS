"""Tests for fuzzy matching and cross-document identifier/financial validation."""

from __future__ import annotations

from agents.doc_verify.schemas.input import (
    ApplicationContext,
    BorrowerProfile,
    DocumentRecord,
)
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.validators.cross_document import run_cross_document_validation
from agents.doc_verify.validators.format_validators import compute_gstin_checksum
from agents.doc_verify.validators.fuzzy_matcher import match_addresses, match_names


def test_fuzzy_name_and_address_matching():
    r1 = match_names("Sri Murugan Textiles Pvt. Ltd.", "M/s Sri Murugan Textiles Private Limited")
    assert r1.score >= 95.0

    r2 = match_addresses(
        "12 Indl Est Rd, Guindy, Chennai TN",
        "12 Industrial Estate Road, Guindy, Chennai Tamil Nadu",
    )
    assert r2.score >= 90.0


def test_ambiguous_name_and_financial_variance(rules: ValidationRuleSet):
    pan = "AABCP1234F"
    g_tn = f"33{pan}1Z" + compute_gstin_checksum(f"33{pan}1Z")
    g_ka = f"29{pan}1Z" + compute_gstin_checksum(f"29{pan}1Z")

    ctx = ApplicationContext(
        application_id="APP_AMB",
        borrower=BorrowerProfile(
            borrower_id="B_AMB",
            business_name="Kaveri Agro Exports",
            legal_name="Kaveri Agro Exports",
            pan_number=pan,
            gstin=g_tn,
        ),
        documents=[
            DocumentRecord(
                document_id="D_GST",
                application_id="APP_AMB",
                borrower_id="B_AMB",
                doc_type="GST_REGISTRATION",
                extracted_payload={
                    "gstin": g_ka,  # different state, same PAN -> ambiguous multi-state
                    "legal_name": "Kaveri Agro Export Services",  # gray zone fuzzy match
                },
            ),
            DocumentRecord(
                document_id="D_BNK",
                application_id="APP_AMB",
                borrower_id="B_AMB",
                doc_type="BANK_STATEMENT",
                extracted_payload={"annualised_credits": 12_500_000.0},
            ),
            DocumentRecord(
                document_id="D_ITR",
                application_id="APP_AMB",
                borrower_id="B_AMB",
                doc_type="ITR",
                extracted_payload={"gross_receipts": 10_000_000.0},
            ),
        ],
        existing_gst_returns=[
            {
                "tax_period": "2025-26",
                "gstr1_outward_taxable_value": 10_000_000.0,
                "gstr3b_outward_taxable_value": 10_000_000.0,
            }
        ],
    )
    c = [0]
    checks, issues, ambiguous, reviews = run_cross_document_validation(ctx, rules, c)
    assert any(a.field_name == "gstin" for a in ambiguous)
    assert any(a.field_name == "turnover_vs_credits" for a in ambiguous)
    assert len(reviews) >= 2
    assert any(ck.is_ambiguous for ck in checks)
    assert any(i.rule_id == "FIN_GST_VS_BANK_WARN" for i in issues)
