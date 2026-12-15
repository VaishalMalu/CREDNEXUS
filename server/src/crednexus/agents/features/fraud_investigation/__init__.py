"""Fraud Investigation feature package exports."""

from crednexus.agents.features.fraud_investigation.agent import FraudInvestigationAgent
from crednexus.agents.features.fraud_investigation.prompts import (
    FRAUD_AGENT_INSTRUCTIONS,
    FRAUD_AGENT_NAME,
    FRAUD_AGENT_ROLE,
)
from crednexus.agents.features.fraud_investigation.schemas import FraudInvestigationOutput
from crednexus.agents.features.fraud_investigation.tools import FraudInvestigationToolkit

__all__ = [
    "FRAUD_AGENT_INSTRUCTIONS",
    "FRAUD_AGENT_NAME",
    "FRAUD_AGENT_ROLE",
    "FraudInvestigationAgent",
    "FraudInvestigationOutput",
    "FraudInvestigationToolkit",
]
