"""Unit tests verifying the flat `src/agents/<agent_name>/` Agno agent structure."""

from __future__ import annotations

from pathlib import Path

from agents import (
    AGNO_AVAILABLE,
    BorrowerVerificationToolkit,
    CamGenerationAgent,
    CamGenerationToolkit,
    CashFlowAnalysisAgent,
    CashFlowToolkit,
    CreditRiskAgent,
    CreditRiskToolkit,
    DocumentIntelligenceAgent,
    DocumentIntelligenceToolkit,
    FraudInvestigationAgent,
    FraudInvestigationToolkit,
    LoanStructuringAgent,
    LoanStructuringToolkit,
    MasterUnderwritingOrchestrator,
    PolicyComplianceAgent,
    PolicyComplianceToolkit,
    VideoVerificationAgent,
    VoiceVerificationAgent,
    build_underwriting_team,
    build_underwriting_workflow,
)
from agents.core import default_agent_guardrails
from agents.underwriting_pipeline import PIPELINE_ORDER


def test_agent_packages_and_standard_files_exist() -> None:
    agents_root = Path(__file__).resolve().parents[2] / "src" / "agents"

    expected_agents = [
        "doc_verify",
        "document_intelligence",
        "cashflow_analysis",
        "fraud_investigation",
        "credit_risk",
        "policy_compliance",
        "loan_structuring",
        "cam_generation",
        "borrower_verification",
    ]
    for agent_name in expected_agents:
        agent_dir = agents_root / agent_name
        assert (agent_dir / "__init__.py").is_file()
        assert (agent_dir / "prompts.py").is_file()
        assert (agent_dir / "schemas.py").is_file()
        assert (agent_dir / "tools.py").is_file()

    pipeline_dir = agents_root / "underwriting_pipeline"
    for fname in ("__init__.py", "orchestrator.py", "team.py", "workflow.py", "schemas.py"):
        assert (pipeline_dir / fname).is_file()

    for core_file in (
        "__init__.py",
        "runtime.py",
        "base.py",
        "guardrails.py",
        "memory.py",
        "tool_registry.py",
    ):
        assert (agents_root / "core" / core_file).is_file()

    for proto_file in ("__init__.py", "a2a_protocol.py", "a2a_client.py", "utcp_client.py"):
        assert (agents_root / "protocols" / proto_file).is_file()


def test_barrel_exports_and_pipeline_order() -> None:
    assert len(PIPELINE_ORDER) == 7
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
        assert cls is not None


def test_agno_toolkits_guardrails_team_and_workflow_wired() -> None:
    toolkits = [
        DocumentIntelligenceToolkit(),
        CashFlowToolkit(),
        FraudInvestigationToolkit(),
        CreditRiskToolkit(),
        PolicyComplianceToolkit(),
        LoanStructuringToolkit(),
        CamGenerationToolkit(),
        BorrowerVerificationToolkit(),
    ]
    for tk in toolkits:
        assert tk.name
        assert len(tk.tools) >= 1

    orch = MasterUnderwritingOrchestrator()
    assert len(orch.agents) == 7

    if AGNO_AVAILABLE:
        assert len(default_agent_guardrails()) == 2
        assert orch.agno_team is not None
        assert len(orch.agno_team.members) == 7
        assert orch.agno_workflow is not None
        assert len(orch.agno_workflow.steps) == 7
        assert build_underwriting_team(orch.agents) is not None
        assert build_underwriting_workflow(orch.agents) is not None
