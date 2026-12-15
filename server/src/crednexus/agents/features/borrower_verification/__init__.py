"""Borrower Verification feature package exports (Voice & Video PD)."""

from crednexus.agents.features.borrower_verification.prompts import (
    VIDEO_AGENT_INSTRUCTIONS,
    VIDEO_AGENT_NAME,
    VIDEO_AGENT_ROLE,
    VOICE_AGENT_INSTRUCTIONS,
    VOICE_AGENT_NAME,
    VOICE_AGENT_ROLE,
)
from crednexus.agents.features.borrower_verification.schemas import (
    VideoVerificationOutput,
    VoiceVerificationOutput,
)
from crednexus.agents.features.borrower_verification.tools import BorrowerVerificationToolkit
from crednexus.agents.features.borrower_verification.video_agent import VideoVerificationAgent
from crednexus.agents.features.borrower_verification.voice_agent import VoiceVerificationAgent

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
