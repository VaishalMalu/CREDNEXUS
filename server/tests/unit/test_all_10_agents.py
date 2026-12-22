"""Unit tests verifying all 10 CredNexus agents (Orchestrator + 9 Specialists)."""

from __future__ import annotations

import pytest

from crednexus.agents.orchestrator.master_orchestrator import MasterUnderwritingOrchestrator
from crednexus.agents.specialists import (
    CamGenerationAgent,
    CashFlowAnalysisAgent,
    CreditRiskAgent,
    DocumentIntelligenceAgent,
    FraudInvestigationAgent,
    LoanStructuringAgent,
    PolicyComplianceAgent,
    VideoVerificationAgent,
    VoiceVerificationAgent,
)
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus, SharedCaseBlackboard


@pytest.mark.asyncio
async def test_all_10_agents_execute_with_a2a_contract():
    context = {
        "borrower": {
            "borrower_id": "MSME_ALL10",
            "business_name": "Kaveri Components",
            "sector": "Motor Vehicle Parts",
            "vintage_years": 5.0,
            "annual_turnover_ttm_inr": 10_000_000,
            "requested_amount_inr": 1_000_000,
            "requested_tenure_months": 36,
        },
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-04-01", "credit": 850_000, "debit": 0, "balance": 250_000, "counterparty": "OEM1", "is_cheque_return": 0}
        ],
        "gst_returns": [{"gstr1_outward_taxable_value": 850_000, "gstr3b_outward_taxable_value": 850_000, "itc_available_gstr2b": 40_000, "itc_claimed_gstr3b": 40_000, "delay_days": 1}],
        "itr_records": [],
        "financial_statements": [],
        "bureau": {"promoter_bureau_score": 760, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 0},
        "kyc": {"kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
        "udyam": {"registration_status": "Active"},
        "documents": [],
        "evidence_gaps": [],
        "policies": [],
        "language": "ta",
        "borrower_message": "What is my status?",
        "consent_captured": True,
    }

    # 1. Test Master Orchestrator (runs 7 underwriting agents + Agno Team + bidirectional A2A)
    orch = MasterUnderwritingOrchestrator()
    assert orch.agno_team is not None
    assert len(orch.agno_team.members) == 7
    bb = await orch.run_case(case_id="CASE_10", borrower_id="MSME_ALL10", context=context)
    assert len(bb.execution_history) == 7
    assert len(bb.a2a_messages) >= 14  # 7 orchestrator requests + 7 specialist A2A messages (+ optional OBJECTION)
    assert any(m.message_type == "CAM_READY" and m.sender_agent == "cam_agent" for m in bb.a2a_messages)
    assert bb.cam_summary["cam_id"].startswith("CAM_")

    # 2. Test all 9 Specialists independently (Agno model wired + A2A message emitted)
    for cls in (
        DocumentIntelligenceAgent,
        CashFlowAnalysisAgent,
        FraudInvestigationAgent,
        CreditRiskAgent,
        PolicyComplianceAgent,
        LoanStructuringAgent,
        CamGenerationAgent,
        VoiceVerificationAgent,
        VideoVerificationAgent,
    ):
        agent = cls()
        assert agent.agno_agent is not None
        assert agent.agno_agent.model is not None
        agent_bb = SharedCaseBlackboard(case_id="CASE_10", borrower_id="MSME_ALL10", correlation_id="CORR_10")
        res = await agent.run_with_contract(
            case_id="CASE_10",
            borrower_id="MSME_ALL10",
            correlation_id="CORR_10",
            loop_no=0,
            trigger="unit_test",
            blackboard=agent_bb,
            context=context,
        )
        assert res.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
        assert len(agent_bb.a2a_messages) == 1
        assert agent_bb.a2a_messages[0].sender_agent == agent.agent_name
