"""In-memory VerificationRepository for unit tests and local dry-run execution."""

from __future__ import annotations

from datetime import UTC, datetime

from agents.doc_verify.schemas.input import ApplicationContext, ReviewResolutionRequest
from agents.doc_verify.schemas.output import HumanReviewItem, VerificationResult
from shared.audit import AuditEvent
from shared.exceptions import ApplicationNotFoundError, ReviewItemNotFoundError


class InMemoryVerificationRepository:
    """Thread-safe-enough async in-memory repository implementing VerificationRepository."""

    def __init__(self, applications: dict[str, ApplicationContext] | None = None) -> None:
        self._applications: dict[str, ApplicationContext] = {
            k: v.model_copy(deep=True) for k, v in (applications or {}).items()
        }
        self._results_by_id: dict[str, VerificationResult] = {}
        self._results_by_key: dict[str, str] = {}
        self._results_by_app: dict[str, list[str]] = {}
        self._review_items: dict[str, HumanReviewItem] = {}
        self._audit_events: dict[str, list[AuditEvent]] = {}

    def seed_application(self, context: ApplicationContext) -> None:
        self._applications[context.application_id] = context.model_copy(deep=True)

    async def get_application_context(self, application_id: str) -> ApplicationContext:
        ctx = self._applications.get(application_id)
        if ctx is None:
            raise ApplicationNotFoundError(
                f"Application '{application_id}' not found.",
                details={"application_id": application_id},
            )
        # Always return a deep copy to guarantee source immutability
        return ctx.model_copy(deep=True)

    async def get_by_idempotency_key(self, idempotency_key: str) -> VerificationResult | None:
        vid = self._results_by_key.get(idempotency_key)
        if not vid:
            return None
        res = self._results_by_id.get(vid)
        return res.model_copy(deep=True) if res else None

    async def get_latest_result(self, application_id: str) -> VerificationResult | None:
        ids = self._results_by_app.get(application_id) or []
        if not ids:
            return None
        return self._results_by_id[ids[-1]].model_copy(deep=True)

    async def list_results(self, application_id: str, *, limit: int = 20) -> list[VerificationResult]:
        ids = list(reversed(self._results_by_app.get(application_id) or []))[:limit]
        return [self._results_by_id[i].model_copy(deep=True) for i in ids]

    async def save_verification_result(self, result: VerificationResult) -> None:
        copy = result.model_copy(deep=True)
        self._results_by_id[copy.verification_id] = copy
        self._results_by_key[copy.idempotency_key] = copy.verification_id
        self._results_by_app.setdefault(copy.application_id, []).append(copy.verification_id)
        for item in copy.human_review_items:
            self._review_items[item.review_id] = item.model_copy(deep=True)

    async def list_review_queue(
        self,
        *,
        application_id: str | None = None,
        status: str = "PENDING_REVIEW",
        limit: int = 100,
    ) -> list[HumanReviewItem]:
        items = list(self._review_items.values())
        if application_id:
            items = [i for i in items if i.application_id == application_id]
        if status and status != "ALL":
            items = [i for i in items if i.review_status == status]
        return [i.model_copy(deep=True) for i in items[:limit]]

    async def resolve_review_item(
        self,
        review_id: str,
        resolution: ReviewResolutionRequest,
    ) -> HumanReviewItem:
        item = self._review_items.get(review_id)
        if item is None:
            raise ReviewItemNotFoundError(f"Review item '{review_id}' not found.")
        updated = item.model_copy(
            update={
                "review_status": resolution.review_status,
                "reviewer_id": resolution.reviewer_id,
                "reviewer_notes": resolution.reviewer_notes,
                "resolved_value": resolution.resolved_value,
                "reviewed_at": datetime.now(UTC),
            }
        )
        self._review_items[review_id] = updated
        return updated.model_copy(deep=True)

    async def append_audit_event(self, event: AuditEvent) -> None:
        self._audit_events.setdefault(event.application_id, []).append(event.model_copy(deep=True))

    async def get_latest_audit_hash(self, application_id: str) -> str | None:
        events = self._audit_events.get(application_id) or []
        return events[-1].event_hash if events else None

    async def list_audit_events(self, application_id: str) -> list[AuditEvent]:
        return [e.model_copy(deep=True) for e in (self._audit_events.get(application_id) or [])]
