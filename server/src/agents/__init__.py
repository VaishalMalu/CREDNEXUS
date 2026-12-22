"""CredNexus Extensible Agno Agent Platform (`src/agents/<agent_name>/`)."""

from agents.borrower_verification import (
    BorrowerVerificationToolkit,
    VideoVerificationAgent,
    VoiceVerificationAgent,
)
from agents.cam_generation import CamGenerationAgent, CamGenerationToolkit
from agents.cashflow_analysis import CashFlowAnalysisAgent, CashFlowToolkit
from agents.core import (
    AGNO_AVAILABLE,
    GLOBAL_TOOL_REGISTRY,
    BaseUnderwritingAgent,
    CredNexusAgnoModel,
    build_agno_orchestrator_team,
    build_agno_specialist,
    build_agno_workflow,
    run_agno_specialist,
)
from agents.credit_risk import CreditRiskAgent, CreditRiskToolkit
from agents.document_intelligence import (
    DocumentIntelligenceAgent,
    DocumentIntelligenceToolkit,
)
from agents.fraud_investigation import (
    FraudInvestigationAgent,
    FraudInvestigationToolkit,
)
from agents.loan_structuring import LoanStructuringAgent, LoanStructuringToolkit
from agents.policy_compliance import (
    PolicyComplianceAgent,
    PolicyComplianceToolkit,
)
from agents.underwriting_pipeline import (
    DELTA_AFFECTED_AGENTS,
    MAX_ORCHESTRATOR_HOPS,
    PIPELINE_ORDER,
    MasterUnderwritingOrchestrator,
    build_underwriting_team,
    build_underwriting_workflow,
)

__all__ = [
    "AGNO_AVAILABLE",
    "DELTA_AFFECTED_AGENTS",
    "GLOBAL_TOOL_REGISTRY",
    "MAX_ORCHESTRATOR_HOPS",
    "PIPELINE_ORDER",
    "BaseUnderwritingAgent",
    "BorrowerVerificationToolkit",
    "CamGenerationAgent",
    "CamGenerationToolkit",
    "CashFlowAnalysisAgent",
    "CashFlowToolkit",
    "CredNexusAgnoModel",
    "CreditRiskAgent",
    "CreditRiskToolkit",
    "DocumentIntelligenceAgent",
    "DocumentIntelligenceToolkit",
    "FraudInvestigationAgent",
    "FraudInvestigationToolkit",
    "LoanStructuringAgent",
    "LoanStructuringToolkit",
    "MasterUnderwritingOrchestrator",
    "PolicyComplianceAgent",
    "PolicyComplianceToolkit",
    "VideoVerificationAgent",
    "VoiceVerificationAgent",
    "build_agno_orchestrator_team",
    "build_agno_specialist",
    "build_agno_workflow",
    "build_underwriting_team",
    "build_underwriting_workflow",
    "run_agno_specialist",
]
