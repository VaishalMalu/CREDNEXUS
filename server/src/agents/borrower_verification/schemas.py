"""Pydantic schemas for Borrower Verification feature."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class VoiceVerificationOutput(BaseModel):
    intent: str = ""
    reply_text: str = ""
    language: str = "en"
    adapter_mode: str = ""
    tts_provider: str = ""


class VideoVerificationOutput(BaseModel):
    consent_captured: bool = False
    consent_timestamp: Any | None = None
    consent_scope: str = "VIDEO_KYC"
    session_id: str | None = None
    checklist: list[dict[str, Any]] = Field(default_factory=list)
    review_status: str = "CONSENT_REQUIRED"
    biometric_claim: bool = False
