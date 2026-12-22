"""Agno Toolkit for Document Intelligence feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.document_intelligence.application.services.constitution_checklist import (
    evaluate_hdfc_msme_checklist,
)


class DocumentIntelligenceToolkit(AgnoToolkit):
    """Exposes deterministic MSME document checklist evaluation as an Agno Toolkit."""

    def __init__(self) -> None:
        super().__init__(
            name="document_intelligence_tools",
            tools=[self.run_constitution_checklist],
        )

    def run_constitution_checklist(
        self,
        borrower: dict[str, Any],
        documents: list[dict[str, Any]] | None = None,
        kyc: dict[str, Any] | None = None,
        udyam: dict[str, Any] | None = None,
    ) -> str:
        """Evaluate borrower documents against HDFC 6-group MSME constitution and turnover rules."""
        result = evaluate_hdfc_msme_checklist(
            borrower=borrower,
            documents=documents or [],
            kyc=kyc,
            udyam=udyam,
        )
        return json.dumps(result, default=str)
