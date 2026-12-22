"""Borrower Verification feature package exports (Voice & Video PD)."""

from agents.borrower_verification.prompts import (
    VIDEO_AGENT_INSTRUCTIONS,
    VIDEO_AGENT_NAME,
    VIDEO_AGENT_ROLE,
    VOICE_AGENT_INSTRUCTIONS,
    VOICE_AGENT_NAME,
    VOICE_AGENT_ROLE,
)
from agents.borrower_verification.schemas import (
    VideoVerificationOutput,
    VoiceVerificationOutput,
)
from agents.borrower_verification.tools import BorrowerVerificationToolkit
from agents.borrower_verification.video_agent import VideoVerificationAgent
from agents.borrower_verification.voice_agent import VoiceVerificationAgent

__all__ = [
    "VIDEO_AGENT_INSTRUCTIONS",
    "VIDEO_AGENT_NAME",
    "VIDEO_AGENT_ROLE",
    "VOICE_AGENT_INSTRUCTIONS",
    "VOICE_AGENT_NAME",
    "VOICE_AGENT_ROLE",
    "BorrowerVerificationToolkit",
    "VideoVerificationAgent",
    "VideoVerificationOutput",
    "VoiceVerificationAgent",
    "VoiceVerificationOutput",
]
