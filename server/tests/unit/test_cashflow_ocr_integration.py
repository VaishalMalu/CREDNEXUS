"""Phase 2 unit tests for Agent 2 OCR financial data integration."""

from __future__ import annotations

from pathlib import Path

import pytest

from crednexus.agents.features.cashflow_analysis import CashFlowAnalysisAgent
from crednexus.modules.document_intelligence.domain.schemas import (
    BankStatementFields,
    BankTransactionLineItem,
    ExtractedCaseDocumentPackage,
    GstReturnFields,
    ItrFinancialFields,
    SourceLineagePointer,
)
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus, SharedCaseBlackboard


def _base_borrower() -> dict:
    return {
        "borrower_id": "MSME_OCR_P2",
        "business_name": "Madurai Metal Works",
        "constitution": "Proprietorship",
        "sector": "Manufacturing",
        "vintage_years": 5.0,
        "annual_turnover_ttm_inr": 15_000_000,
        "requested_amount_inr": 2_000_000,
        "requested_tenure_months": 36,
    }


@pytest.mark.asyncio
async def test_phase2_reuses_pdf_extractor_supplements_missing_records_and_guards_incomplete_ratios(
    tmp_path: Path,
) -> None:
    fs_file = tmp_path / "audited_fs_fy25.txt"
    fs_file.write_text(
        "Audited Balance Sheet & Profit and Loss FY 2024-25\n"
        "Gross Turnover: INR 15,000,000.00\n"
        "EBITDA: INR 2,200,000.00\n"
        "Tangible Net Worth: INR 4,500,000.00\n",
        encoding="utf-8",
    )
    itr_file = tmp_path / "itr_ay25.txt"
    itr_file.write_text(
        "Income Tax Return Acknowledgement\n"
        "Assessment Year: 2024-25\n"
        "Gross Receipts: INR 15,000,000.00\n",
        encoding="utf-8",
    )
    gst_file = tmp_path / "gstr3b_fy25.txt"
    gst_file.write_text(
        "GSTR-3B Return Summary FY 2024-25\n"
        "GSTIN: 33AABCS1429B1Z5\n"
        "Outward Taxable Supplies: INR 14,500,000.00\n",
        encoding="utf-8",
    )

    ctx = {
        "borrower": _base_borrower(),
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 1_200_000, "debit": 0, "balance": 300_000, "is_cheque_return": 0}
        ],
        "gst_returns": [],
        "itr_records": [],
        "financial_statements": [],
        "bureau": {"total_outstanding_inr": 1_000_000},
        "documents": [
            {"document_id": "DOC_FS_OCR", "doc_type": "FINANCIAL_STATEMENT", "file_name": fs_file.name, "storage_uri": str(fs_file), "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_ITR_OCR", "doc_type": "ITR", "file_name": itr_file.name, "storage_uri": str(itr_file), "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_GST_OCR", "doc_type": "GST_RETURN", "file_name": gst_file.name, "storage_uri": str(gst_file), "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
        ],
    }
    bb = SharedCaseBlackboard(case_id="CASE_P2_OCR", borrower_id="MSME_OCR_P2", correlation_id="CORR_P2_1")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_P2_OCR",
        borrower_id="MSME_OCR_P2",
        correlation_id="CORR_P2_1",
        loop_no=0,
        trigger="phase2_test",
        blackboard=bb,
        context=ctx,
    )

    assert res.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
    assert res.confidence == 0.92
    assert len(bb.financial_metrics) == 36
    assert bb.financial_metrics["fs_revenue_inr"] == 15_000_000.0
    assert bb.financial_metrics["itr_gross_receipts_inr"] == 15_000_000.0
    assert bb.financial_metrics["gst_turnover_inr"] == 14_500_000.0

    # Missing liability/debt fields on OCR-extracted FS must NOT be interpreted as zero.
    assert bb.financial_metrics["tol_tnw"] is None
    assert bb.financial_metrics["current_ratio"] is None
    assert bb.financial_metrics["undisclosed_liab_pct"] is None

    recon = res.output_payload["ocr_reconciliation"]
    assert set(recon["supplemented_domains"]) == {"financial_statements", "gst_returns", "itr_records"}
    assert set(recon["incomplete_or_unavailable_ratios"]) == {"tol_tnw", "current_ratio", "undisclosed_liab_pct"}
    assert "ocr_financial_statements" in res.output_payload["data_sources_used"]
    assert "DOC_FS_OCR.turnover_or_receipts_inr" in res.output_payload["evidence_lineage"]
    assert any(f.category == "INCOMPLETE_BALANCE_SHEET_COMPONENTS" for f in res.findings)
    assert len(bb.a2a_messages) == 1
    assert bb.a2a_messages[0].recipient_agent == "credit_risk_agent"


@pytest.mark.asyncio
async def test_phase2_package_transactions_and_never_map_total_debt_to_term_loans() -> None:
    pkg = ExtractedCaseDocumentPackage(
        case_id="CASE_PKG",
        bank_statement=BankStatementFields(
            closing_balance=500_000.0,
            transactions=[
                BankTransactionLineItem(
                    txn_id="EXT_T1",
                    txn_date="2025-04-05",
                    raw_narration="NEFT BUYER A",
                    cleaned_counterparty_name="BUYER A",
                    credit_amount=800_000.0,
                    debit_amount=0.0,
                    running_balance=500_000.0,
                    lineage=SourceLineagePointer(source_doc_id="DOC_BS_PKG", page_number=1, confidence_score=0.92),
                ),
            ],
        ),
        gst_returns=[
            GstReturnFields(
                return_month="2025-04",
                taxable_outward_supplies=750_000.0,
                b2b_sales_value=750_000.0,
                eligible_itc_amount=50_000.0,
                filing_delay_days=2,
            )
        ],
        itr_financials=[
            ItrFinancialFields(
                assessment_year="2024-25",
                gross_revenue_from_operations=9_600_000.0,
                ebitda=1_400_000.0,
                tangible_net_worth=3_000_000.0,
                total_debt=2_500_000.0,
            )
        ],
        field_lineage={
            "itr.total_debt": SourceLineagePointer(source_doc_id="DOC_ITR_PKG", page_number=2, confidence_score=0.90),
        },
        metadata={"ocr_confidence": 0.91},
    )

    ctx = {
        "borrower": _base_borrower(),
        "transactions": [],
        "gst_returns": [],
        "itr_records": [],
        "financial_statements": [],
        "bureau": {"total_outstanding_inr": 2_500_000.0},
        "extracted_package": pkg,
    }
    bb = SharedCaseBlackboard(case_id="CASE_PKG", borrower_id="MSME_OCR_P2", correlation_id="CORR_PKG")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_PKG",
        borrower_id="MSME_OCR_P2",
        correlation_id="CORR_PKG",
        loop_no=0,
        trigger="package_test",
        blackboard=bb,
        context=ctx,
    )

    assert bb.financial_metrics["total_credits_inr"] == 800_000.0
    assert bb.financial_metrics["gst_turnover_inr"] == 750_000.0
    assert bb.financial_metrics["itr_gross_receipts_inr"] == 9_600_000.0
    # total_debt must NOT be mapped to term_loans, so liability/debt ratios stay unavailable.
    assert bb.financial_metrics["tol_tnw"] is None
    assert bb.financial_metrics["undisclosed_liab_pct"] is None
    assert "bank_transaction.EXT_T1" in res.output_payload["evidence_lineage"]


@pytest.mark.asyncio
async def test_phase2_never_fabricates_transactions_and_enforces_confidence_gating() -> None:
    ctx = {
        "borrower": _base_borrower(),
        "transactions": [],
        "gst_returns": [],
        "itr_records": [],
        "financial_statements": [],
        "documents": [
            {
                "document_id": "DOC_BS_SUMMARY_ONLY",
                "doc_type": "BANK_STATEMENT",
                "processing_status": "EXTRACTED",
                "ocr_confidence": 0.95,
                "extraction": {
                    "doc_type": "BANK_STATEMENT",
                    "doc_type_match": True,
                    "ocr_confidence": 0.95,
                    "needs_manual_review": False,
                    "extracted_amounts_sample": ["500,000.00", "250,000.00"],
                    "structured_fields": {"closing_balance_inr": 350_000.0},
                    "field_lineage": {"closing_balance_inr": {"source_doc_id": "DOC_BS_SUMMARY_ONLY", "page_number": 1, "confidence_score": 0.95}},
                },
            },
            {
                "document_id": "DOC_ITR_NO_CONF",
                "doc_type": "ITR",
                "processing_status": "EXTRACTED",
                "ocr_confidence": None,
                "extraction": {
                    "doc_type": "ITR",
                    "doc_type_match": True,
                    "needs_manual_review": False,
                    "reporting_periods": ["FY 2024-25"],
                    "structured_fields": {"turnover_or_receipts_inr": 12_000_000.0, "assessment_years": ["2024-25"]},
                },
            },
            {
                "document_id": "DOC_FS_BORDERLINE",
                "doc_type": "FINANCIAL_STATEMENT",
                "processing_status": "EXTRACTED",
                "ocr_confidence": 0.65,
                "extraction": {
                    "doc_type": "FINANCIAL_STATEMENT",
                    "doc_type_match": True,
                    "ocr_confidence": 0.65,
                    "needs_manual_review": False,
                    "reporting_periods": ["FY 2024-25"],
                    "structured_fields": {"turnover_or_receipts_inr": 14_000_000.0},
                },
            },
        ],
    }

    # Default threshold 0.70 rejects missing confidence (None) and 0.65, and never fabricates txns
    bb_default = SharedCaseBlackboard(case_id="CASE_GATE_1", borrower_id="MSME_OCR_P2", correlation_id="CORR_G1")
    res_default = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_GATE_1",
        borrower_id="MSME_OCR_P2",
        correlation_id="CORR_G1",
        loop_no=0,
        trigger="gating_test",
        blackboard=bb_default,
        context=ctx,
    )

    assert bb_default.financial_metrics["total_credits_inr"] == 0.0
    assert bb_default.financial_metrics["bank_months_present"] == 0
    assert bb_default.financial_metrics["itr_gross_receipts_inr"] is None
    assert bb_default.financial_metrics["fs_revenue_inr"] is None
    recon = res_default.output_payload["ocr_reconciliation"]
    assert recon["ocr_confidence_threshold"] == 0.70
    reasons = {u["source_doc_id"]: u["reason"] for u in recon["untrusted_or_skipped_extractions"]}
    assert reasons["DOC_ITR_NO_CONF"] == "ocr_confidence_missing"
    assert reasons["DOC_FS_BORDERLINE"] == "low_ocr_confidence"
    assert any(f.category == "OCR_CONFIDENCE_MISSING" for f in res_default.findings)

    # Configurable threshold 0.60 accepts 0.65 FS while still rejecting None confidence ITR
    bb_custom = SharedCaseBlackboard(case_id="CASE_GATE_2", borrower_id="MSME_OCR_P2", correlation_id="CORR_G2")
    res_custom = await CashFlowAnalysisAgent(ocr_confidence_threshold=0.60).run_with_contract(
        case_id="CASE_GATE_2",
        borrower_id="MSME_OCR_P2",
        correlation_id="CORR_G2",
        loop_no=0,
        trigger="gating_test_custom",
        blackboard=bb_custom,
        context=ctx,
    )
    assert bb_custom.financial_metrics["fs_revenue_inr"] == 14_000_000.0
    assert bb_custom.financial_metrics["itr_gross_receipts_inr"] is None
    assert res_custom.output_payload["ocr_reconciliation"]["ocr_confidence_threshold"] == 0.60


@pytest.mark.asyncio
async def test_phase2_db_primary_deduplicates_and_reports_ocr_db_discrepancies() -> None:
    pkg = ExtractedCaseDocumentPackage(
        case_id="CASE_RECON",
        bank_statement=BankStatementFields(
            transactions=[
                BankTransactionLineItem(
                    txn_id="T1",
                    txn_date="2025-04-01",
                    credit_amount=1_000_000.0,
                    debit_amount=0.0,
                    running_balance=400_000.0,
                )
            ]
        ),
        gst_returns=[GstReturnFields(return_month="2025-04", taxable_outward_supplies=900_000.0)],
        itr_financials=[ItrFinancialFields(assessment_year="FY2024-25", gross_revenue_from_operations=10_000_000.0)],
        metadata={"ocr_confidence": 0.95},
    )

    ctx = {
        "borrower": _base_borrower(),
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-04-01", "credit": 1_000_000, "debit": 0, "balance": 400_000, "is_cheque_return": 0}
        ],
        "gst_returns": [
            {"tax_period": "2025-04", "gstr1_outward_taxable_value": 1_000_000, "gstr3b_outward_taxable_value": 1_000_000}
        ],
        "itr_records": [{"financial_year": "FY2024-25", "gross_receipts": 10_000_000}],
        "financial_statements": [
            {
                "financial_year": "FY2024-25",
                "revenue": 10_000_000,
                "ebitda": 1_500_000,
                "net_worth": 2_000_000,
                "working_capital_loans": 0.0,
                "term_loans": 0.0,
                "current_maturities_term_loans": 0.0,
                "trade_payables": 0.0,
                "other_current_liabilities": 0.0,
            }
        ],
        "extracted_package": pkg,
        "documents": [
            {
                "document_id": "DOC_FS_DIFF",
                "doc_type": "FINANCIAL_STATEMENT",
                "processing_status": "EXTRACTED",
                "ocr_confidence": 0.94,
                "extraction": {
                    "doc_type": "FINANCIAL_STATEMENT",
                    "doc_type_match": True,
                    "ocr_confidence": 0.94,
                    "needs_manual_review": False,
                    "reporting_periods": ["FY2024-25"],
                    "structured_fields": {"turnover_or_receipts_inr": 15_000_000.0, "ebitda_inr": 1_500_000.0},
                    "field_lineage": {"turnover_or_receipts_inr": {"source_doc_id": "DOC_FS_DIFF", "page_number": 1, "confidence_score": 0.94}},
                },
            }
        ],
    }
    bb = SharedCaseBlackboard(case_id="CASE_RECON", borrower_id="MSME_OCR_P2", correlation_id="CORR_REC")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_RECON",
        borrower_id="MSME_OCR_P2",
        correlation_id="CORR_REC",
        loop_no=0,
        trigger="recon_test",
        blackboard=bb,
        context=ctx,
    )

    # DB remains primary and records are NOT duplicated.
    assert bb.financial_metrics["total_credits_inr"] == 1_000_000.0
    assert bb.financial_metrics["gst_turnover_inr"] == 1_000_000.0
    assert bb.financial_metrics["itr_years_filed"] == 1
    assert bb.financial_metrics["fs_revenue_inr"] == 10_000_000.0
    # Explicit zeros in DB financial statement preserve tol_tnw == 0.0.
    assert bb.financial_metrics["tol_tnw"] == 0.0

    recon = res.output_payload["ocr_reconciliation"]
    assert recon["supplemented_domains"] == []
    assert len(recon["discrepancies"]) == 1
    assert recon["discrepancies"][0]["field"] == "fs_revenue_inr"
    assert recon["discrepancies"][0]["ocr_value"] == 15_000_000.0
    assert recon["discrepancies"][0]["db_value"] == 10_000_000.0
    assert any(f.category == "OCR_DB_RECONCILIATION_MISMATCH" for f in res.findings)
