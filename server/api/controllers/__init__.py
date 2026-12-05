"""API Controllers Layer — thin HTTP adapters delegating to domain modules."""

from .a2a import A2AController
from .aa_realtime import AccountAggregatorController
from .auth import AuthController
from .cases import ApplicationsController, DocumentsController
from .underwriting import UnderwritingController
from .verification_admin import AdminController, VideoController, VoiceController
from .video_pd import VideoPDController

__all__ = [
    "A2AController",
    "AccountAggregatorController",
    "AdminController",
    "ApplicationsController",
    "AuthController",
    "DocumentsController",
    "UnderwritingController",
    "VideoController",
    "VideoPDController",
    "VoiceController",
]
