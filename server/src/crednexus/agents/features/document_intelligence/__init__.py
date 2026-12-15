"""Document Intelligence feature package exports."""

from crednexus.agents.features.document_intelligence.agent import DocumentIntelligenceAgent
from crednexus.agents.features.document_intelligence.prompts import (
    DOCUMENT_AGENT_INSTRUCTIONS,
    DOCUMENT_AGENT_NAME,
    DOCUMENT_AGENT_ROLE,
)
from crednexus.agents.features.document_intelligence.schemas import DocumentChecklistOutput
from crednexus.agents.features.document_intelligence.tools import DocumentIntelligenceToolkit

__all__ = [
    "DOCUMENT_AGENT_INSTRUCTIONS",
    "DOCUMENT_AGENT_NAME",
    "DOCUMENT_AGENT_ROLE",
    "DocumentChecklistOutput",
    "DocumentIntelligenceAgent",
    "DocumentIntelligenceToolkit",
]
