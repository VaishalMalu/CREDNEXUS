"""API Request/Response Validation Schemas."""

from .aa import AAConsentRequest, AAFetchRequest, DigiLockerFetchRequest
from .auth import LanguageUpdateRequest, LoginRequest, RegisterRequest
from .cases import CreateApplicationRequest
from .underwriting import (
    EvidenceGapRequest,
    OfficerDecisionRequest,
    RunUnderwritingRequest,
    ScenarioSimRequest,
)
from .verification import (
    PolicyUpdateRequest,
    VideoCreateRequest,
    VideoReviewRequest,
    VoiceTurnRequest,
)

__all__ = [
    "AAConsentRequest",
    "AAFetchRequest",
    "CreateApplicationRequest",
    "DigiLockerFetchRequest",
    "EvidenceGapRequest",
    "LanguageUpdateRequest",
    "LoginRequest",
    "OfficerDecisionRequest",
    "PolicyUpdateRequest",
    "RegisterRequest",
    "RunUnderwritingRequest",
    "ScenarioSimRequest",
    "VideoCreateRequest",
    "VideoReviewRequest",
    "VoiceTurnRequest",
]
