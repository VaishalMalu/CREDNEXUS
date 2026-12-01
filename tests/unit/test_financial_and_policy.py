"""Unit tests for deterministic financial math, fraud graph, policy engine, and delta recalculation."""

from __future__ import annotations

import pytest

from crednexus.agents.orchestrator.master_orchestrator import MasterUnderwritingOrchestrator
from crednexus.modules.financial_engine.application.services.calculator import (
    calculate_emi,
    compute_case_financial_metrics,
    simulate_financial_scenario,
)
from crednexus.modules.fraud_investigation.application.services.fraud_detector import (
    investigate_transactions,
)
from crednexus.modules.policy_compliance.application.services.policy_engine import evaluate_policies
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus


def test_emi_calculation_standard():
    # INR 10,00,000 at 12% p.a. for 12 months => ~88,848.79
    emi = calculate_emi(1_000_000, 12.0, 12)
    assert 88_848.0 <= emi <= 88_850.0


def test_scenario_simulator_stress():
    sim = simulate_financial_scenario(
        requested_amount_inr=1_200_000,
        tenure_months=36,
        annual_rate_pct=10.5,
        monthly_surplus_inr=80_000,
        existing_monthly_emi_inr=10_000,
        cashflow_stress_pct=25.0,
    )
    assert sim["stressed_monthly_surplus_inr"] == 60_000.0
    assert sim["projected_dscr"] is not None
    assert len(sim["first_12_months_schedule"]) == 12


def test_fraud_roundtrip_detection():
    txns = [
        {"txn_id": "T1", "txn_date": "2025-05-01", "counterparty": "ABC Traders", "credit": 500_000, "debit": 0, "is_cheque_return": 0},
        {"txn_id": "T2", "txn_date": "2025-05-02", "counterparty": "ABC Traders", "credit": 0, "debit": 495_000, "is_cheque_return": 0},
        {"txn_id": "T3", "txn_date": "2025-05-10", "counterparty": "Genuine Buyer", "credit": 500_000, "debit": 0, "is_cheque_return": 0},
    ]
    res = investigate_transactions(
        case_id="CASE_RT",
        transactions=txns,
        metrics={"total_credits_inr": 1_000_000, "undisclosed_liab_pct": 0.0},
    )
    assert res["roundtrip_share_detected"] == 0.5
    assert len(res["relationships"]) == 1
    assert any(f.category == "CIRCULAR_FUND_MOVEMENT" for f in res["findings"])


def test_policy_engine_distinguishes_zero_and_missing():
    policies = [
        {"policy_id": "POL007", "category": "Bureau", "parameter": "written_off_flag", "operator": "==", "threshold": "0", "unit": "flag", "severity": "Hard stop", "action_on_breach": "Reject", "rule_text": "No write-off", "source_type": "Synthetic"},
        {"policy_id": "POL008", "category": "Cash flow", "parameter": "dscr_bank_verified", "operator": ">=", "threshold": "1.0", "unit": "x", "severity": "Hard stop", "action_on_breach": "Reject", "rule_text": "DSCR >= 1", "source_type": "Synthetic"},
    ]
    evals = evaluate_policies(
        case_id="C1",
        borrower_id="B1",
        policies=policies,
        parameter_values={"written_off_flag": 0, "dscr_bank_verified": None},
    )
    by_id = {e["policy_id"]: e for e in evals}
    assert by_id["POL007"]["result"] == "PASS"
    assert by_id["POL008"]["result"] == "DATA_MISSING"


@pytest.mark.asyncio
async def test_delta_recalculation_skips_unchanged_agents():
    orch = MasterUnderwritingOrchestrator()
    context = {
        "borrower": {
            "borrower_id": "MSME_TEST",
            "business_name": "Test Mfg",
            "sector": "Food Products",
            "vintage_years": 4.0,
            "annual_turnover_ttm_inr": 10_000_000,
            "requested_amount_inr": 1_000_000,
            "requested_tenure_months": 36,
        },
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 800_000, "debit": 0, "balance": 200_000, "counterparty": "Buyer1", "is_cheque_return": 0}
        ],
        "gst_returns": [{"gstr1_outward_taxable_value": 800_000, "gstr3b_outward_taxable_value": 800_000, "itc_available_gstr2b": 50_000, "itc_claimed_gstr3b": 50_000, "delay_days": 0}],
        "itr_records": [],
        "financial_statements": [],
        "bureau": {"promoter_bureau_score": 740, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 0},
        "kyc": {"kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
        "udyam": {"registration_status": "Active"},
        "documents": [],
        "evidence_gaps": [],
        "policies": [],
    }

    bb = await orch.run_case(
        case_id="CASE_DELTA",
        borrower_id="MSME_TEST",
        context=context,
        changed_modules=["gst_reconciliation"],
        loop_no=1,
        trigger="gst_evidence_updated",
    )
    statuses = {r.agent_name: r.status for r in bb.execution_history}
    assert statuses["document_agent"] == AgentExecutionStatus.SKIPPED_UNCHANGED
    assert statuses["fraud_agent"] == AgentExecutionStatus.SKIPPED_UNCHANGED
    assert statuses["cashflow_agent"] != AgentExecutionStatus.SKIPPED_UNCHANGED
    assert statuses["cam_agent"] != AgentExecutionStatus.SKIPPED_UNCHANGED
