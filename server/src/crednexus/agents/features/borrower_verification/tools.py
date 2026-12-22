"""Agno Toolkit for Borrower Verification (Voice & Video PD)."""

from __future__ import annotations

import json

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.video_verification.application.services.video_service import (
    get_default_checklist,
)
from crednexus.modules.voice_verification.application.services.voice_service import (
    generate_voice_assistant_reply,
)


class BorrowerVerificationToolkit(AgnoToolkit):
    """Exposes multilingual voice verification and video KYC checklist tools to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="borrower_verification_tools",
            tools=[self.draft_voice_reply, self.get_video_kyc_checklist],
        )

    def draft_voice_reply(
        self,
        language: str,
        borrower_message: str,
        pending_gaps: list[str] | None = None,
        application_status: str = "UNDER_INVESTIGATION",
    ) -> str:
        """Generate a consent-safe multilingual (EN/TA/HI) borrower verification reply."""
        result = generate_voice_assistant_reply(
            language=language,
            borrower_message=borrower_message,
            pending_gaps=pending_gaps or [],
            application_status=application_status,
        )
        return json.dumps(result, default=str)

    def get_video_kyc_checklist(self) -> str:
        """Return the default consent-gated Video PD / KYC checklist items."""
        return json.dumps(get_default_checklist(), default=str)
