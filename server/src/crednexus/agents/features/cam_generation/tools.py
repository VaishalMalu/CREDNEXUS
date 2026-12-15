"""Agno Toolkit for CAM Generation feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.cam_generation.application.services.cam_builder import build_cam_payload


class CamGenerationToolkit(AgnoToolkit):
    """Exposes deterministic CAM assembly to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="cam_generation_tools",
            tools=[self.assemble_cam],
        )

    def assemble_cam(
        self,
        case_id: str,
        borrower: dict[str, Any],
        metrics: dict[str, Any],
        risk_assessment: dict[str, Any],
        proposal: dict[str, Any],
        narrative_summary: str,
        kyc: dict[str, Any] | None = None,
        bureau: dict[str, Any] | None = None,
        findings: list[dict[str, Any]] | None = None,
        policy_evaluations: list[dict[str, Any]] | None = None,
        evidence_gaps: list[dict[str, Any]] | None = None,
    ) -> str:
        """Assemble the structured Credit Appraisal Memo payload from verified underwriting outputs."""
        result = build_cam_payload(
            case_id=case_id,
            borrower=borrower,
            kyc=kyc,
            bureau=bureau,
            metrics=metrics,
            findings=findings or [],
            policy_evaluations=policy_evaluations or [],
            risk_assessment=risk_assessment,
            proposal=proposal,
            evidence_gaps=evidence_gaps or [],
            narrative_summary=narrative_summary,
        )
        return json.dumps(result, default=str)
