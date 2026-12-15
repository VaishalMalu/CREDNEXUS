"""Unit tests verifying the feature-wise Agno agent file structure & backward compatibility."""

from __future__ import annotations

from pathlib import Path

from crednexus.agents import (
    AGNO_AVAILABLE,
    CamGenerationAgent,
    CashFlowAnalysisAgent,
    CreditRiskAgent,
    DocumentIntelligenceAgent,
    FraudInvestigationAgent,
    LoanStructuringAgent,
    MasterUnderwritingOrchestrator,
    PolicyComplianceAgent,
    VideoVerificationAgent,
    VoiceVerificationAgent,
)
from crednexus.agents.agno_runtime import (
    CredNexusAgnoModel as ShimCredNexusAgnoModel,
)
from crednexus.agents.agno_runtime import (
    build_agno_specialist as shim_build_agno_specialist,
)
from crednexus.agents.core import (
    CredNexusAgnoModel,
    build_agno_specialist,
    default_agent_guardrails,
)
from crednexus.agents.features import (
    BorrowerVerificationToolkit,
    CamGenerationToolkit,
    CashFlowToolkit,
    CreditRiskToolkit,
    DocumentIntelligenceToolkit,
    FraudInvestigationToolkit,
    LoanStructuringToolkit,
    PolicyComplianceToolkit,
    build_underwriting_team,
    build_underwriting_workflow,
)
from crednexus.agents.orchestrator.master_orchestrator import (
    PIPELINE_ORDER as SHIM_PIPELINE_ORDER,
)
from crednexus.agents.orchestrator.master_orchestrator import (
    MasterUnderwritingOrchestrator as ShimOrchestrator,
)
from crednexus.agents.specialists import (
    CamGenerationAgent as ShimCamAgent,
)
from crednexus.agents.specialists import (
    CashFlowAnalysisAgent as ShimCashFlowAgent,
)
from crednexus.agents.specialists import (
    CreditRiskAgent as ShimCreditRiskAgent,
)
from crednexus.agents.specialists import (
    DocumentIntelligenceAgent as ShimDocumentAgent,
)
from crednexus.agents.specialists import (
    FraudInvestigationAgent as ShimFraudAgent,
)
from crednexus.agents.specialists import (
    LoanStructuringAgent as ShimLoanStructuringAgent,
)
from crednexus.agents.specialists import (
    PolicyComplianceAgent as ShimPolicyAgent,
)
from crednexus.agents.specialists import (
    VideoVerificationAgent as ShimVideoAgent,
)
from crednexus.agents.specialists import (
    VoiceVerificationAgent as ShimVoiceAgent,
)


def test_feature_packages_and_standard_files_exist() -> None:
    agents_root = Path(__file__).resolve().parents[2] / "src" / "crednexus" / "agents"
    features_root = agents_root / "features"

    expected_specialist_features = [
        "document_intelligence",
        "cashflow_analysis",
        "fraud_investigation",
        "credit_risk",
        "policy_compliance",
        "loan_structuring",
        "cam_generation",
        "borrower_verification",
    ]
    for feature in expected_specialist_features:
        feature_dir = features_root / feature
        assert (feature_dir / "__init__.py").is_file()
        assert (feature_dir / "prompts.py").is_file()
        assert (feature_dir / "schemas.py").is_file()
        assert (feature_dir / "tools.py").is_file()

    pipeline_dir = features_root / "underwriting_pipeline"
    for fname in ("__init__.py", "orchestrator.py", "team.py", "workflow.py", "schemas.py"):
        assert (pipeline_dir / fname).is_file()

    for core_file in ("__init__.py", "runtime.py", "base.py", "guardrails.py", "memory.py", "tool_registry.py"):
        assert (agents_root / "core" / core_file).is_file()

    for proto_file in ("__init__.py", "a2a_protocol.py", "a2a_client.py", "utcp_client.py"):
        assert (agents_root / "protocols" / proto_file).is_file()


def test_backward_compatible_shims_resolve_identically() -> None:
    assert MasterUnderwritingOrchestrator is ShimOrchestrator
    assert CredNexusAgnoModel is ShimCredNexusAgnoModel
    assert build_agno_specialist is shim_build_agno_specialist
    assert len(SHIM_PIPELINE_ORDER) == 7

    assert DocumentIntelligenceAgent is ShimDocumentAgent
    assert CashFlowAnalysisAgent is ShimCashFlowAgent
    assert FraudInvestigationAgent is ShimFraudAgent
    assert CreditRiskAgent is ShimCreditRiskAgent
    assert PolicyComplianceAgent is ShimPolicyAgent
    assert LoanStructuringAgent is ShimLoanStructuringAgent
    assert CamGenerationAgent is ShimCamAgent
    assert VoiceVerificationAgent is ShimVoiceAgent
    assert VideoVerificationAgent is ShimVideoAgent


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
