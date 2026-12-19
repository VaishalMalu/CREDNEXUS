"""Repository interface for retrieving MSME application data and persisting verification results."""

from __future__ import annotations

from typing import Protocol

from agents.doc_verify.schemas.input import ApplicationContext, ReviewResolutionRequest
from agents.doc_verify.schemas.output import HumanReviewItem, VerificationResult
from shared.audit import AuditEvent


class VerificationRepository(Protocol):
    """Read-only access to borrower/document sources + write access to verification tables."""

    async def get_application_context(self, application_id: str) -> ApplicationContext:
        """Fetch borrower profile, documents, extracted fields, and financial records."""
        ...

    async def get_by_idempotency_key(self, idempotency_key: str) -> VerificationResult | None:
        """Return an existing verification result matching `idempotency_key`, if any."""
        ...

    async def get_latest_result(self, application_id: str) -> VerificationResult | None:
        """Return the latest stored verification result for `application_id`."""
        ...

    async def list_results(self, application_id: str, *, limit: int = 20) -> list[VerificationResult]:
        """List historical verification runs for `application_id`."""
        ...

    async def save_verification_result(self, result: VerificationResult) -> None:
        """Persist VerificationResult, issues, and human review items idempotently."""
        ...

    async def list_review_queue(
        self,
        *,
        application_id: str | None = None,
        status: str = "PENDING_REVIEW",
        limit: int = 100,
    ) -> list[HumanReviewItem]:
        """List human-in-the-loop review items."""
        ...

    async def resolve_review_item(
        self,
        review_id: str,
        resolution: ReviewResolutionRequest,
    ) -> HumanReviewItem:
        """Update a review queue item with an officer decision."""
        ...

    async def append_audit_event(self, event: AuditEvent) -> None:
        """Append a tamper-evident hash-chained audit log event."""
        ...

    async def get_latest_audit_hash(self, application_id: str) -> str | None:
        """Return the latest `event_hash` for `application_id`, or None."""
        ...

    async def list_audit_events(self, application_id: str) -> list[AuditEvent]:
        """List audit events for `application_id` in chronological order."""
        ...
