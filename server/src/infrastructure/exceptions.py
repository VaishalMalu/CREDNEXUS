"""Domain and application exception hierarchy shared across CredNexus & all agents."""

from __future__ import annotations


class CredNexusError(Exception):
    """Base exception for all CredNexus domain, platform, and agent errors."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(CredNexusError):
    status_code = 422
    error_code = "VALIDATION_ERROR"


class NotFoundError(CredNexusError):
    status_code = 404
    error_code = "NOT_FOUND"


class ApplicationNotFoundError(NotFoundError):
    error_code = "APPLICATION_NOT_FOUND"


class ReviewItemNotFoundError(NotFoundError):
    error_code = "REVIEW_ITEM_NOT_FOUND"


class AuthenticationError(CredNexusError):
    status_code = 401
    error_code = "AUTHENTICATION_FAILED"


class AuthorizationError(CredNexusError):
    status_code = 403
    error_code = "FORBIDDEN"


class ConflictError(CredNexusError):
    status_code = 409
    error_code = "CONFLICT"


class PromptInjectionError(CredNexusError):
    status_code = 400
    error_code = "PROMPT_INJECTION_DETECTED"


class PolicyViolationError(CredNexusError):
    status_code = 422
    error_code = "POLICY_VIOLATION"


class ExternalProviderError(CredNexusError):
    status_code = 503
    error_code = "PROVIDER_UNAVAILABLE"


class ConfigurationError(CredNexusError):
    status_code = 500
    error_code = "CONFIGURATION_ERROR"


class RepositoryError(CredNexusError):
    status_code = 502
    error_code = "REPOSITORY_ERROR"


class DeterministicLockViolationError(CredNexusError):
    status_code = 500
    error_code = "DETERMINISTIC_LOCK_VIOLATION"
