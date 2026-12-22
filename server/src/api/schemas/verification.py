"""Voice, Video KYC, and Admin Policy Validators."""

from __future__ import annotations

from pydantic import BaseModel, Field


class VoiceTurnRequest(BaseModel):
    case_id: str
    language: str = Field(default="en", pattern="^(en|ta|hi)$")
    consent_captured: bool = True
    message: str = Field(min_length=1, max_length=1000)


class VideoCreateRequest(BaseModel):
    case_id: str
    consent_captured: bool = True
    language: str = Field(default="en", pattern="^(en|ta|hi)$")


class VideoReviewRequest(BaseModel):
    review_status: str = Field(pattern="^(VERIFIED_BY_OFFICER|FLAGGED_FOR_FOLLOWUP|REJECTED)$")
    notes: str = Field(min_length=3)


class PolicyUpdateRequest(BaseModel):
    threshold: str
    is_active: bool = True
