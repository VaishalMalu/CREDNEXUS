"""Orchestration service for `doc_verify` using centralized audit, config & workflow."""

from __future__ import annotations

from agents.doc_verify.config import apply_rule_overrides
from agents.doc_verify.repositories.base import VerificationRepository
from agents.doc_verify.schemas.input import ReviewResolutionRequest, VerifyApplicationRequest
from agents.doc_verify.schemas.output import HumanReviewItem, VerificationResult
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.services.idempotency import compute_idempotency_key
from agents.doc_verify.workflow import run_verification_workflow
from config.settings import PlatformSettings
from shared.audit import AuditEvent, build_audit_event


class DocumentVerificationService:
    """High-level facade supporting independent execution & multi-agent workflows."""

    def __init__(
        self,
        *,
        repository: VerificationRepository,
        settings: PlatformSettings,
        base_rules: ValidationRuleSet,
    ) -> None:
        self._repo = repository
        self._settings = settings
        self._base_rules = base_rules

    async def _log_audit(
        self,
        *,
        application_id: str,
        borrower_id: str | None = None,
        verification_id: str | None = None,
        action: str,
        actor_type: str = "AGENT",
        actor_id: str = "doc_verify",
        entity_ref: str | None = None,
        details: dict | None = None,
    ) -> AuditEvent:
        prev_hash = await self._repo.get_latest_audit_hash(application_id)
        event = build_audit_event(
            application_id=application_id,
            borrower_id=borrower_id,
            verification_id=verification_id,
            action=action,
            actor_type=actor_type,
            actor_id=actor_id,
            entity_ref=entity_ref,
            details=details,
            prev_event_hash=prev_hash,
        )
        await self._repo.append_audit_event(event)
        return event

    async def verify_application(self, request: VerifyApplicationRequest) -> VerificationResult:
        context = await self._repo.get_application_context(request.application_id)
        rules = apply_rule_overrides(self._base_rules, request.rule_overrides)

        idempotency_key = compute_idempotency_key(
            context=context,
            rules=rules,
            explicit_key=request.idempotency_key,
        )

        if self._settings.idempotency_enabled and not request.force_reverify:
            existing = await self._repo.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                await self._log_audit(
                    application_id=context.application_id,
                    borrower_id=context.borrower.borrower_id,
                    verification_id=existing.verification_id,
                    action="VERIFICATION_IDEMPOTENT_REPLAY",
                    actor_id=request.requested_by,
                    details={"idempotency_key": idempotency_key},
                )
                return existing.model_copy(update={"idempotent_replay": True})

        await self._log_audit(
            application_id=context.application_id,
            borrower_id=context.borrower.borrower_id,
            action="VERIFICATION_STARTED",
            actor_id=request.requested_by,
            details={
                "ruleset_version": rules.ruleset_version,
                "document_count": len(context.documents),
                "force_reverify": request.force_reverify,
            },
        )

        try:
            result = await run_verification_workflow(
                context=context,
                rules=rules,
                settings=self._settings,
                idempotency_key=idempotency_key,
                enable_llm=request.enable_llm_reasoning,
            )
        except Exception as exc:
            await self._log_audit(
                application_id=context.application_id,
                borrower_id=context.borrower.borrower_id,
                action="VERIFICATION_FAILED",
                actor_id=request.requested_by,
                details={"error_type": type(exc).__name__, "error": str(exc)[:300]},
            )
            raise

        await self._repo.save_verification_result(result)

        if result.prompt_injection_flags:
            await self._log_audit(
                application_id=context.application_id,
                borrower_id=context.borrower.borrower_id,
                verification_id=result.verification_id,
                action="SECURITY_PROMPT_INJECTION_OR_GUARD_FLAG",
                actor_type="GUARDRAIL",
                actor_id="prompt_and_output_guard",
                details={"flags": result.prompt_injection_flags[:20]},
            )

        await self._log_audit(
            application_id=context.application_id,
            borrower_id=context.borrower.borrower_id,
            verification_id=result.verification_id,
            action="VERIFICATION_COMPLETED",
            actor_id=request.requested_by,
            details={
                "decision": result.decision.value,
                "financial_analysis_ready": result.financial_analysis_ready,
                "issue_counts": result.issue_counts,
                "human_review_count": len(result.human_review_items),
                "llm_provider": result.llm_provider,
                "llm_fallback_used": result.llm_fallback_used,
                "llm_fallback_reason": result.llm_fallback_reason,
                "duration_ms": result.duration_ms,
            },
        )
        return result

    async def get_latest_result(self, application_id: str) -> VerificationResult | None:
        return await self._repo.get_latest_result(application_id)

    async def list_results(
        self, application_id: str, *, limit: int = 20
    ) -> list[VerificationResult]:
        return await self._repo.list_results(application_id, limit=limit)

    async def list_review_queue(
        self,
        *,
        application_id: str | None = None,
        status: str = "PENDING_REVIEW",
        limit: int = 100,
    ) -> list[HumanReviewItem]:
        return await self._repo.list_review_queue(
            application_id=application_id,
            status=status,
            limit=limit,
        )

    async def resolve_review_item(
        self,
        review_id: str,
        resolution: ReviewResolutionRequest,
    ) -> HumanReviewItem:
        updated = await self._repo.resolve_review_item(review_id, resolution)
        await self._log_audit(
            application_id=updated.application_id,
            action="HUMAN_REVIEW_RESOLVED",
            actor_type="HUMAN_OFFICER",
            actor_id=resolution.reviewer_id,
            entity_ref=review_id,
            details={
                "field_name": updated.field_name,
                "review_status": updated.review_status,
            },
        )
        return updated

    async def list_audit_events(self, application_id: str) -> list[AuditEvent]:
        return await self._repo.list_audit_events(application_id)

    @property
    def rules(self) -> ValidationRuleSet:
        return self._base_rules
