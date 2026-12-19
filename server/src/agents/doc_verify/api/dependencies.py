"""FastAPI dependency providers for `doc_verify` using centralized config & database."""

from __future__ import annotations

import hmac

from fastapi import Depends, Header

from agents.doc_verify.config import get_default_rules
from agents.doc_verify.repositories.base import VerificationRepository
from agents.doc_verify.repositories.memory_repo import InMemoryVerificationRepository
from agents.doc_verify.repositories.supabase_repo import SupabaseDocumentRepository
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.services.verification_service import DocumentVerificationService
from config.settings import PlatformSettings, get_platform_settings
from database.supabase import build_supabase_client
from shared.exceptions import AuthenticationError, ConfigurationError

_singleton_repo: VerificationRepository | None = None


def build_repository(settings: PlatformSettings) -> VerificationRepository:
    global _singleton_repo
    if _singleton_repo is not None:
        return _singleton_repo
    if settings.supabase_configured:
        _singleton_repo = SupabaseDocumentRepository(build_supabase_client(settings))
    elif settings.app_env == "production":
        raise ConfigurationError(
            "Supabase credentials are required when APP_ENV=production."
        )
    else:
        _singleton_repo = InMemoryVerificationRepository()
    return _singleton_repo


def get_repository(
    settings: PlatformSettings = Depends(get_platform_settings),
) -> VerificationRepository:
    return build_repository(settings)


def get_rules() -> ValidationRuleSet:
    return get_default_rules()


def get_verification_service(
    settings: PlatformSettings = Depends(get_platform_settings),
    repository: VerificationRepository = Depends(get_repository),
    rules: ValidationRuleSet = Depends(get_rules),
) -> DocumentVerificationService:
    return DocumentVerificationService(
        repository=repository,
        settings=settings,
        base_rules=rules,
    )


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: PlatformSettings = Depends(get_platform_settings),
) -> None:
    """Enforce constant-time API key check whenever platform API key is configured."""
    expected = settings.platform_api_key
    if not expected:
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise AuthenticationError("Invalid or missing X-API-Key header.")
