"""Feature-wise Agno agent packages for CredNexus."""

from crednexus.agents.features.borrower_verification import (
    BorrowerVerificationToolkit,
    VideoVerificationAgent,
    VoiceVerificationAgent,
)
from crednexus.agents.features.cam_generation import CamGenerationAgent, CamGenerationToolkit
from crednexus.agents.features.cashflow_analysis import CashFlowAnalysisAgent, CashFlowToolkit
from crednexus.agents.features.credit_risk import CreditRiskAgent, CreditRiskToolkit
from crednexus.agents.features.document_intelligence import (
    DocumentIntelligenceAgent,
    DocumentIntelligenceToolkit,
)
from crednexus.agents.features.fraud_investigation import (
    FraudInvestigationAgent,
    FraudInvestigationToolkit,
)
from crednexus.agents.features.loan_structuring import LoanStructuringAgent, LoanStructuringToolkit
from crednexus.agents.features.policy_compliance import (
    PolicyComplianceAgent,
    PolicyComplianceToolkit,
)
from crednexus.agents.features.underwriting_pipeline import (
    DELTA_AFFECTED_AGENTS,
    MAX_ORCHESTRATOR_HOPS,
    PIPELINE_ORDER,
    MasterUnderwritingOrchestrator,
    build_underwriting_team,
    build_underwriting_workflow,
)

__all__ = [
    "DELTA_AFFECTED_AGENTS",
    "MAX_ORCHESTRATOR_HOPS",
    "PIPELINE_ORDER",
    "BorrowerVerificationToolkit",
    "CamGenerationAgent",
    "CamGenerationToolkit",
    "CashFlowAnalysisAgent",
    "CashFlowToolkit",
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
    "build_underwriting_team",
    "build_underwriting_workflow",
]
