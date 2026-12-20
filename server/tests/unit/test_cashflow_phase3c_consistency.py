"""Unit & end-to-end tests for Phase 3C financial consistency across calculator, Agent 2, API workspace, simulator, Credit Risk, and Policy Agent."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from litestar.testing import AsyncTestClient

from crednexus.agents.cashflow_agent.agent import CashFlowAnalysisAgent as LegacyShimCashFlowAgent
from crednexus.agents.core.tool_registry import GLOBAL_TOOL_REGISTRY, FinancialMetricsToolInput
from crednexus.agents.features.cashflow_analysis import (
    CashFlowAnalysisAgent,
    CashFlowToolkit,
    compute_verified_case_financials,
)
from crednexus.agents.features.underwriting_pipeline import MasterUnderwritingOrchestrator
from crednexus.infrastructure.database.session import reset_engine
from crednexus.modules.financial_engine.application.services.calculator import (
    calculate_emi,
    compute_case_financial_metrics,
    simulate_financial_scenario,
)
from crednexus.shared.config import get_settings
from crednexus.shared.contracts.agent_contract import SharedCaseBlackboard


def _six_month_bank_context(
    *,
    sales: float = 500_000.0,
    opex: float | None = 350_000.0,
    rate_pct: float | None = 12.0,
    tenure: int | None = 36,
    ebitda: float | None = None,
    existing_emi: float | None = 25_000.0,
) -> dict[str, Any]:
    txns: list[dict[str, Any]] = []
    for i in range(1, 7):
        ym = f"2025-0{i}"
        txns.append(
            {
                "txn_id": f"S{i}",
                "txn_date": f"{ym}-05",
                "credit": sales,
                "debit": 0.0,
                "balance": 300_000.0,
                "narration": "CUSTOMER RECEIPT AGAINST SALES INVOICE",
                "counterparty": "OEM CUSTOMER",
                "is_cheque_return": 0,
            }
        )
        if opex is not None:
            txns.append(
                {
                    "txn_id": f"O{i}",
                    "txn_date": f"{ym}-10",
                    "credit": 0.0,
                    "debit": opex,
                    "balance": 200_000.0,
                    "narration": "OFFICE RENT & PAYROLL PAYMENT",
                    "counterparty": "VENDOR",
                    "is_cheque_return": 0,
                }
            )
        if existing_emi is not None and existing_emi > 0:
            txns.append(
                {
                    "txn_id": f"E{i}",
                    "txn_date": f"{ym}-15",
                    "credit": 0.0,
                    "debit": existing_emi,
                    "balance": 175_000.0,
                    "narration": "HDFC LOAN EMI",
                    "txn_category": "EMI",
                    "is_cheque_return": 0,
                }
            )

    borrower: dict[str, Any] = {
        "borrower_id": "BORR_P3C",
        "business_name": "Kaveri Precision",
        "vintage_years": 5.0,
        "annual_turnover_ttm_inr": sales * 12,
        "requested_amount_inr": 1_200_000.0,
    }
    if rate_pct is not None:
        borrower["proposed_rate_pct"] = rate_pct
    if tenure is not None:
        borrower["requested_tenure_months"] = tenure

    fs = [{"financial_year": "FY2024-25", "revenue": sales * 12, "ebitda": ebitda, "net_worth": 3_000_000.0}] if ebitda is not None else []
    return {
        "application_id": "APP_P3C",
        "borrower": borrower,
        "transactions": txns,
        "gst_returns": [{"tax_period": "2025-01", "gstr1_outward_taxable_value": sales * 6, "gstr3b_outward_taxable_value": sales * 6}],
        "itr_records": [{"financial_year": "FY2024-25", "gross_receipts": sales * 12}],
        "financial_statements": fs,
        "bureau": {"promoter_bureau_score": 760, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 300_000},
        "kyc": {"kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
        "udyam": {"registration_status": "Active"},
        "policies": [
            {
                "policy_id": "POL009",
                "category": "Cash flow",
                "parameter": "dscr_bank_verified",
                "operator": ">=",
                "threshold": "1.25",
                "unit": "x",
                "severity": "Soft flag",
                "action_on_breach": "Flag",
                "rule_text": "DSCR >= 1.25",
                "source_type": "internal",
                "is_active": True,
            }
        ],
    }


def test_calculator_never_defaults_rate_tenure_or_14pct_proxy_and_preserves_36_keys() -> None:
    txns = [
        {"txn_id": f"T{i}", "txn_date": f"2025-0{i}-05", "credit": 500_000, "debit": 25_000, "txn_category": "EMI", "balance": 200_000}
        for i in range(1, 7)
    ]
    # 1) Missing rate -> no fabricated 11% EMI/DSCR/FOIR
    m_no_rate = compute_case_financial_metrics(
        borrower={"requested_amount_inr": 1_000_000, "requested_tenure_months": 36},
        transactions=txns,
        gst_returns=[],
        itr_records=[],
        financial_statements=[{"financial_year": "FY2024-25", "revenue": 6_000_000, "ebitda": 1_200_000}],
        bureau_record=None,
    )
    assert len(m_no_rate) == 36
    assert m_no_rate["proposed_emi_inr"] is None
    assert m_no_rate["dscr_bank_verified"] is None
    assert m_no_rate["stressed_dscr_20pct_shock"] is None
    assert m_no_rate["foir"] is None
    assert m_no_rate["true_foir_with_shadow_debt"] is None
    assert m_no_rate["avg_balance_to_emi"] is None

    # 2) Missing tenure -> no fabricated 36-month EMI/DSCR
    m_no_tenure = compute_case_financial_metrics(
        borrower={"requested_amount_inr": 1_000_000, "proposed_rate_pct": 11.5},
        transactions=txns,
        gst_returns=[],
        itr_records=[],
        financial_statements=[{"financial_year": "FY2024-25", "revenue": 6_000_000, "ebitda": 1_200_000}],
        bureau_record=None,
    )
    assert m_no_tenure["proposed_emi_inr"] is None
    assert m_no_tenure["dscr_bank_verified"] is None

    # 3) Missing EBITDA / negative EBITDA / zero EBITDA never trigger 14% gross credit proxy
    m_no_fs = compute_case_financial_metrics(
        borrower={"requested_amount_inr": 1_000_000, "requested_tenure_months": 36, "proposed_rate_pct": 12.0},
        transactions=txns,
        gst_returns=[],
        itr_records=[],
        financial_statements=[],
        bureau_record=None,
    )
    assert m_no_fs["proposed_emi_inr"] == calculate_emi(1_000_000, 12.0, 36)
    assert m_no_fs["dscr_bank_verified"] is None

    m_neg_ebitda = compute_case_financial_metrics(
        borrower={"requested_amount_inr": 1_000_000, "requested_tenure_months": 36, "proposed_rate_pct": 12.0},
        transactions=txns,
        gst_returns=[],
        itr_records=[],
        financial_statements=[{"financial_year": "FY2024-25", "ebitda": -200_000.0}],
        bureau_record=None,
    )
    assert m_neg_ebitda["dscr_bank_verified"] is None

    m_zero_ebitda = compute_case_financial_metrics(
        borrower={"requested_amount_inr": 1_000_000, "requested_tenure_months": 36, "proposed_rate_pct": 12.0},
        transactions=txns,
        gst_returns=[],
        itr_records=[],
        financial_statements=[{"financial_year": "FY2024-25", "ebitda": 0.0}],
        bureau_record=None,
    )
    assert m_zero_ebitda["dscr_bank_verified"] == 0.0


def test_unknown_effective_debt_service_never_converted_to_zero_and_simulator_preserves_none_and_negative() -> None:
    # 1) Simulator with unknown surplus (None) or unknown existing EMI (None) must keep projected_dscr None
    sim_null_surplus = simulate_financial_scenario(
        requested_amount_inr=1_000_000,
        tenure_months=36,
        annual_rate_pct=11.0,
        monthly_surplus_inr=None,
        existing_monthly_emi_inr=0.0,
        cashflow_stress_pct=15.0,
    )
    assert sim_null_surplus["proposed_emi_inr"] > 0
    assert sim_null_surplus["stressed_monthly_surplus_inr"] is None
    assert sim_null_surplus["projected_dscr"] is None

    sim_null_emi = simulate_financial_scenario(
        requested_amount_inr=1_000_000,
        tenure_months=36,
        annual_rate_pct=11.0,
        monthly_surplus_inr=120_000.0,
        existing_monthly_emi_inr=None,
        cashflow_stress_pct=15.0,
    )
    assert sim_null_emi["total_monthly_obligations_inr"] is None
    assert sim_null_emi["projected_dscr"] is None

    sim_neg_surplus = simulate_financial_scenario(
        requested_amount_inr=1_000_000,
        tenure_months=36,
        annual_rate_pct=11.0,
        monthly_surplus_inr=-50_000.0,
        existing_monthly_emi_inr=10_000.0,
        cashflow_stress_pct=20.0,
    )
    assert sim_neg_surplus["stressed_monthly_surplus_inr"] == -60_000.0
    assert sim_neg_surplus["projected_dscr"] is None

    # 2) compute_verified_case_financials with unknown existing debt (<6M txns, 0 EMI debits, no declared debt)
    ctx_short = {
        "application_id": "APP_UNK_DEBT",
        "borrower": {"borrower_id": "B1", "requested_amount_inr": 1_000_000, "requested_tenure_months": 36, "proposed_rate_pct": 12.0},
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 500_000, "debit": 200_000, "narration": "SALES RECEIPT / RENT"},
        ],
        "financial_statements": [{"financial_year": "FY2024-25", "revenue": 6_000_000, "ebitda": 1_200_000}],
    }
    bb = SharedCaseBlackboard(case_id="CASE_UNK_DEBT", borrower_id="B1", correlation_id="C1")
    verified = compute_verified_case_financials(ctx_short, case_id="CASE_UNK_DEBT", borrower_id="B1", blackboard=bb)
    assert len(bb.a2a_messages) == 0
    assert bb.financial_metrics == {}
    assert verified["spec_outputs"]["effective_monthly_debt_service"] is None
    assert verified["spec_outputs"]["dscr_after_proposed_loan"] is None


@pytest.mark.asyncio
async def test_no_stale_dscr_leakage_to_credit_risk_and_policy_on_missing_and_negative_cashflow() -> None:
    orch = MasterUnderwritingOrchestrator()

    # 1) Missing operating expense evidence (6M inflows only, no FS) -> DSCR stays None across Agent 2, Risk, and Policy
    ctx_missing_opex = _six_month_bank_context(sales=500_000.0, opex=None, rate_pct=12.0, tenure=36, ebitda=None)
    bb_miss = await orch.run_case(case_id="CASE_MISS_OPEX", borrower_id="BORR_P3C", context=ctx_missing_opex)
    assert bb_miss.financial_metrics["dscr_bank_verified"] is None
    assert bb_miss.risk_assessment["debt_service_context"]["cash_available_for_debt_service"] is None
    assert any(d["feature"] == "dscr_bank_verified" and d["value"] == "MISSING" for d in bb_miss.risk_assessment["shap_feature_drivers"])
    assert any(p["parameter"] == "dscr_bank_verified" and p["result"] == "DATA_MISSING" for p in bb_miss.policy_evaluations)

    # 2) Negative bank net operating cash flow (sales 200k < opex 350k, no FS) -> DSCR None, negative surplus noted
    ctx_neg = _six_month_bank_context(sales=200_000.0, opex=350_000.0, rate_pct=12.0, tenure=36, ebitda=None)
    bb_neg = await orch.run_case(case_id="CASE_NEG_CF", borrower_id="BORR_P3C", context=ctx_neg)
    cf_neg = next(r for r in bb_neg.execution_history if r.agent_name == "cashflow_agent").output_payload
    assert cf_neg["cash_available_for_debt_service"] == -150_000.0
    assert bb_neg.financial_metrics["dscr_bank_verified"] is None
    assert any("Negative verified monthly net operating cash flow" in lim for lim in bb_neg.risk_assessment["data_limitations"])
    assert any(p["parameter"] == "dscr_bank_verified" and p["result"] == "DATA_MISSING" for p in bb_neg.policy_evaluations)

    # 3) Positive verified bank net cash flow (sales 500k, opex 350k, no FS) -> synced DSCR across Agent 2, Risk, Policy
    ctx_pos = _six_month_bank_context(sales=500_000.0, opex=350_000.0, rate_pct=12.0, tenure=36, ebitda=None)
    bb_pos = await orch.run_case(case_id="CASE_POS_CF", borrower_id="BORR_P3C", context=ctx_pos)
    cf_pos = next(r for r in bb_pos.execution_history if r.agent_name == "cashflow_agent").output_payload
    assert cf_pos["cash_available_for_debt_service"] == 150_000.0
    assert bb_pos.financial_metrics["dscr_bank_verified"] == cf_pos["dscr_after_proposed_loan"]
    assert any(p["parameter"] == "dscr_bank_verified" and p["result"] == "PASS" for p in bb_pos.policy_evaluations)


def test_toolkit_registry_and_legacy_shim_consistency() -> None:
    assert LegacyShimCashFlowAgent is CashFlowAnalysisAgent
    assert "proposed_rate_pct" in FinancialMetricsToolInput.model_fields
    schemas = {s["name"]: s for s in GLOBAL_TOOL_REGISTRY.list_schemas()}
    assert "proposed_rate_pct" in schemas["compute_financial_metrics"]["parameters"]["properties"]
    reg_res = GLOBAL_TOOL_REGISTRY.invoke(
        "compute_financial_metrics",
        {
            "borrower": {"requested_amount_inr": 1_000_000, "requested_tenure_months": 36},
            "financial_statements": [{"financial_year": "FY2024-25", "ebitda": 1_200_000}],
        },
    )
    assert reg_res["proposed_emi_inr"] is None

    tk = CashFlowToolkit()
    m = json.loads(
        tk.compute_financial_metrics(
            borrower={"requested_amount_inr": 1_000_000, "requested_tenure_months": 36},
            financial_statements=[{"financial_year": "FY2024-25", "ebitda": 1_200_000}],
        )
    )
    assert m["proposed_emi_inr"] is None

    sim = json.loads(
        tk.simulate_stress_scenario(
            requested_amount_inr=1_200_000,
            tenure_months=36,
            annual_rate_pct=10.5,
            monthly_surplus_inr=80_000.0,
            existing_monthly_emi_inr=10_000.0,
            cashflow_stress_pct=25.0,
        )
    )
    assert sim["stressed_monthly_surplus_inr"] == 60_000.0
    assert sim["projected_dscr"] is not None


@pytest.mark.asyncio
async def test_phase3c_workspace_simulator_cam_and_7_agents_end_to_end(tmp_path: Path) -> None:
    db_file = tmp_path / "p3c_e2e.db"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["LLM_PRIMARY_PROVIDER"] = "deterministic_rules"
    os.environ["CAM_OUTPUT_DIR"] = str(tmp_path / "cams")
    os.environ["FILE_STORAGE_DIR"] = str(tmp_path / "uploads")
    get_settings.cache_clear()
    reset_engine()

    from api.main import create_app

    app = create_app()
    try:
        async with AsyncTestClient(app=app) as client:
            tok = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"email": "officer@crednexus.in", "password": "CredNexus@2026"},
                )
            ).json()["access_token"]
            headers = {"Authorization": f"Bearer {tok}"}

            # 1) Seeded CASE00001 with explicit 10.75% rate -> workspace EMI must match 10.75% (not 11.0%)
            ws1_res = await client.get("/api/v1/underwriting/cases/CASE00001", headers=headers)
            assert ws1_res.status_code == 200
            ws1 = ws1_res.json()
            assert ws1["borrower"]["proposed_rate_pct"] == 10.75
            expected_c1_emi = calculate_emi(
                float(ws1["borrower"]["requested_amount_inr"]),
                10.75,
                int(ws1["borrower"]["requested_tenure_months"]),
            )
            assert ws1["financial_metrics"]["proposed_emi_inr"] == expected_c1_emi
            assert ws1["cashflow_summary"]["proposed_emi"] == expected_c1_emi

            # Simulator on CASE00001 uses verified cash_available_for_debt_service (not mean_monthly_credit * 0.14)
            sim1_res = await client.post(
                "/api/v1/underwriting/cases/CASE00001/simulate",
                headers=headers,
                json={
                    "requested_amount_inr": 1_000_000,
                    "tenure_months": 36,
                    "annual_rate_pct": 10.75,
                    "cashflow_stress_pct": 0.0,
                },
            )
            assert sim1_res.status_code == 201
            assert sim1_res.json()["stressed_monthly_surplus_inr"] == ws1["cashflow_summary"]["cash_available_for_debt_service"]

            # 2) Portal application with missing proposed_rate_pct -> workspace matches Agent 2, Policy DATA_MISSING, CAM N/A
            create_res = await client.post(
                "/api/v1/applications/",
                headers=headers,
                json={
                    "business_name": "Kaveri Phase3C Portal MSME",
                    "owner_name": "Meenakshi Sundaram",
                    "sector": "Manufacturing",
                    "vintage_years": 4.5,
                    "annual_turnover_ttm_inr": 8_000_000,
                    "requested_amount_inr": 900_000,
                    "requested_tenure_months": 36,
                },
            )
            assert create_res.status_code == 201
            cid = create_res.json()["case_id"]

            run_res = await client.post(f"/api/v1/underwriting/cases/{cid}/run", headers=headers, json={})
            assert run_res.status_code == 201
            exec_agents = [e["agent_name"] for e in run_res.json()["executions"]]
            assert exec_agents == [
                "document_agent",
                "cashflow_agent",
                "fraud_agent",
                "credit_risk_agent",
                "policy_agent",
                "loan_structuring_agent",
                "cam_agent",
            ]

            ws_portal = (await client.get(f"/api/v1/underwriting/cases/{cid}", headers=headers)).json()
            assert ws_portal["financial_metrics"]["proposed_emi_inr"] is None
            assert ws_portal["financial_metrics"]["dscr_bank_verified"] is None
            assert ws_portal["cashflow_summary"]["cash_available_for_debt_service"] is None
            assert "Nonex" not in json.dumps(ws_portal["evidence_graph"])
            assert "Nonex" not in json.dumps(ws_portal["cam"])
            assert "N/A" in json.dumps(ws_portal["cam"])
            assert any(p["parameter"] == "dscr_bank_verified" and p["result"] == "DATA_MISSING" for p in ws_portal["policy_evaluations"])

            pdf_res = await client.get(f"/api/v1/underwriting/cases/{cid}/cam/pdf", headers=headers)
            assert pdf_res.status_code == 200
            assert pdf_res.content[:4] == b"%PDF"

            sim_portal = await client.post(
                f"/api/v1/underwriting/cases/{cid}/simulate",
                headers=headers,
                json={"requested_amount_inr": 900_000, "tenure_months": 36, "annual_rate_pct": 11.0, "cashflow_stress_pct": 15.0},
            )
            assert sim_portal.status_code == 201
            assert sim_portal.json()["proposed_emi_inr"] > 0
            assert sim_portal.json()["projected_dscr"] is None
    finally:
        reset_engine()
