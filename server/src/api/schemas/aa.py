"""Account Aggregator & DigiLocker Validators."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AAConsentRequest(BaseModel):
    case_id: str
    fi_types: list[str] = Field(default_factory=lambda: ["DEPOSIT", "GSTR", "ITR", "BUREAU"])
    consent_approved: bool = True


class AAFetchRequest(BaseModel):
    case_id: str
    consent_id: str


class DigiLockerFetchRequest(BaseModel):
    case_id: str
    consent_approved: bool = True
