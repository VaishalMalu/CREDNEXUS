"""Document Verification Agent (`AGT_DOC_01`): initialization and public entry points."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from agno.agent import Agent

from agents.doc_verify.prompts import (
    REASONING_AGENT_INSTRUCTIONS,
    REASONING_AGENT_NAME,
    REASONING_AGENT_ROLE,
)
from agents.doc_verify.rules import (
    apply_rule_overrides,
    compute_idempotency_key,
    get_default_rules,
    load_rules,
)
from agents.doc_verify.schemas import (
    ApplicationContext,
    HumanReviewItem,
    IssueSeverity,
    LLMReasoningReport,
    ReviewResolutionRequest,
    ValidationRuleSet,
    VerificationResult,
    VerifyApplicationRequest,
)
from agents.doc_verify.steps.finalization import log_verification_audit
from agents.doc_verify.tools import DocumentVerificationToolkit
from agents.doc_verify.workflow import run_verification_workflow
from config import PlatformSettings
from infrastructure.security import default_agent_guardrails
from orchestration.base import BaseUnderwritingAgent, hash_payload
from orchestration.contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    AgentFindingDTO,
    FindingSeverity,
    SharedCaseBlackboard,
)
from orchestration.models import (
    DeterministicFallbackModel,
    build_agno_model,
    resolve_platform_settings,
)

_ISSUE_TO_FINDING_SEVERITY: dict[IssueSeverity, FindingSeverity] = {
    IssueSeverity.CRITICAL: FindingSeverity.CRITICAL,
    IssueSeverity.HIGH: FindingSeverity.HIGH,
    IssueSeverity.MEDIUM: FindingSeverity.MEDIUM,
    IssueSeverity.LOW: FindingSeverity.LOW,
}


def build_doc_verify_agent(
    settings: PlatformSettings | None = None,
    *,
    model: Any | None = None,
) -> Agent:
    """Build the native Agno ``Agent`` instance for document verification reasoning."""
    cfg = resolve_platform_settings(settings)
    if model is None:
        model, _, _ = build_agno_model(cfg)
    return Agent(
        name=REASONING_AGENT_NAME,
        role=REASONING_AGENT_ROLE,
        model=model,
        tools=[DocumentVerificationToolkit()],
        instructions=REASONING_AGENT_INSTRUCTIONS,
        pre_hooks=default_agent_guardrails(raise_on_injection=False),
        output_schema=LLMReasoningReport,
        markdown=False,
        telemetry=False,
    )


async def verify_application(
    request: VerifyApplicationRequest,
    *,
    store: Any,
    settings: PlatformSettings | None = None,
    base_rules: ValidationRuleSet | None = None,
) -> VerificationResult:
    """Run document verification with idempotency, persistence, and hash-chained audit logging."""
    cfg = resolve_platform_settings(settings)
    rules = apply_rule_overrides(base_rules or get_default_rules(), request.rule_overrides)
    context = await store.get_application_context(request.application_id)
    key = compute_idempotency_key(context=context, rules=rules, explicit_key=request.idempotency_key)

    if cfg.idempotency_enabled and not request.force_reverify:
        cached = await store.get_by_idempotency_key(key)
        if cached is not None:
            await log_verification_audit(
                store,
                application_id=context.application_id,
                borrower_id=context.borrower.borrower_id,
                verification_id=cached.verification_id,
                action="VERIFICATION_IDEMPOTENT_REPLAY",
                actor_id=request.requested_by,
                details={"idempotency_key": key},
            )
            return cached.model_copy(update={"idempotent_replay": True})

    await log_verification_audit(
        store,
        application_id=context.application_id,
        borrower_id=context.borrower.borrower_id,
        action="VERIFICATION_STARTED",
        actor_id=request.requested_by,
        details={"ruleset_version": rules.ruleset_version, "doc_count": len(context.documents)},
    )
    try:
        result = await run_verification_workflow(
            context=context,
            rules=rules,
            settings=cfg,
            idempotency_key=key,
            enable_llm=request.enable_llm_reasoning,
        )
    except Exception as exc:
        await log_verification_audit(
            store,
            application_id=context.application_id,
            borrower_id=context.borrower.borrower_id,
            action="VERIFICATION_FAILED",
            actor_id=request.requested_by,
            details={"error_type": type(exc).__name__, "error": str(exc)[:300]},
        )
        raise

    await store.save_verification_result(result)
    if result.prompt_injection_flags:
        await log_verification_audit(
            store,
            application_id=context.application_id,
            borrower_id=context.borrower.borrower_id,
            verification_id=result.verification_id,
            action="SECURITY_PROMPT_INJECTION_OR_GUARD_FLAG",
            actor_type="GUARDRAIL",
            actor_id="prompt_and_output_guard",
            details={"flags": result.prompt_injection_flags[:20]},
        )
    await log_verification_audit(
        store,
        application_id=context.application_id,
        borrower_id=context.borrower.borrower_id,
        verification_id=result.verification_id,
        action="VERIFICATION_COMPLETED",
        actor_id=request.requested_by,
        details={
            "decision": result.decision.value,
            "financial_analysis_ready": result.financial_analysis_ready,
            "issue_counts": result.issue_counts,
            "llm_fallback_used": result.llm_fallback_used,
            "duration_ms": result.duration_ms,
        },
    )
    return result


async def resolve_review_item(
    review_id: str,
    resolution: ReviewResolutionRequest,
    *,
    store: Any,
) -> HumanReviewItem:
    """Resolve a human-in-the-loop review item and append a hash-chained audit record."""
    updated = await store.resolve_review_item(review_id, resolution)
    await log_verification_audit(
        store,
        application_id=updated.application_id,
        action="HUMAN_REVIEW_RESOLVED",
        actor_type="HUMAN_OFFICER",
        actor_id=resolution.reviewer_id,
        entity_ref=review_id,
        details={"field_name": updated.field_name, "review_status": updated.review_status},
    )
    return updated


class DocVerifyAgent(BaseUnderwritingAgent):
    """Standardized BaseUnderwritingAgent adapter for the Document Verification workflow."""

    agent_id = "AGT_DOC_01"
    agent_name = "doc_verify_agent"
    feature_name = "doc_verify"

    def __init__(
        self,
        *args: Any,
        settings: PlatformSettings | None = None,
        base_rules: ValidationRuleSet | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.settings = settings
        self.base_rules = base_rules
        self.toolkit = DocumentVerificationToolkit()
        self.agno_agent = build_doc_verify_agent(self.settings)

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()

        cfg = resolve_platform_settings(self.settings)
        rules = self.base_rules or get_default_rules()
        app_ctx = context.get("doc_verify_context")
        if app_ctx is None and context.get("doc_verify_store") is not None:
            app_ctx = await context["doc_verify_store"].get_application_context(request.case_id)
        if not isinstance(app_ctx, ApplicationContext):
            raise ValueError(
                "DocVerifyAgent requires context['doc_verify_context'] (ApplicationContext) "
                "or context['doc_verify_store']."
            )

        idem_key = compute_idempotency_key(context=app_ctx, rules=rules)
        result = await run_verification_workflow(
            context=app_ctx,
            rules=rules,
            settings=cfg,
            idempotency_key=idem_key,
            enable_llm=context.get("enable_llm_reasoning"),
        )

        blackboard.extracted_fields["doc_verify_result"] = result.model_dump(mode="json")
        blackboard.extracted_fields["doc_verify_handoff"] = result.handoff_payload.model_dump(
            mode="json"
        )
        blackboard.extracted_fields["financial_analysis_ready"] = result.financial_analysis_ready

        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="cashflow_agent" if result.financial_analysis_ready else "orchestrator",
            message_type="FINDING_REPORT" if result.financial_analysis_ready else "EVIDENCE_GAP",
            payload={
                "verification_id": result.verification_id,
                "decision": result.decision.value,
                "financial_analysis_ready": result.financial_analysis_ready,
                "readiness_reason": result.readiness_reason,
                "issue_counts": result.issue_counts,
            },
        )

        findings = [
            AgentFindingDTO(
                finding_id=iss.issue_id,
                agent_name=self.agent_name,
                category=iss.category,
                severity=_ISSUE_TO_FINDING_SEVERITY.get(iss.severity, FindingSeverity.MEDIUM),
                confidence=result.overall_confidence,
                title=iss.rule_id,
                explanation=iss.message,
                source_document_refs=([iss.document_id] if iss.document_id else [])
                + list(iss.related_document_ids),
                recommended_action=iss.recommended_action or None,
            )
            for iss in result.issues
        ]
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=(
                AgentExecutionStatus.FALLBACK_APPLIED
                if result.llm_fallback_used
                else AgentExecutionStatus.COMPLETED
            ),
            confidence=result.overall_confidence,
            findings=findings,
            evidence_references=list(result.handoff_payload.verified_document_ids),
            output_payload=result.model_dump(mode="json"),
            started_at=started_at,
            ended_at=datetime.now(UTC),
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=result.llm_provider or "deterministic_only",
            model_name=result.llm_model or DeterministicFallbackModel().id,
            fallback_level="explicit_fallback" if result.llm_fallback_used else "primary",
            input_hash=hash_payload(request.input_payload),
            output_hash=hash_payload({"verification_id": result.verification_id}),
        )


__all__ = [
    "DocVerifyAgent",
    "build_doc_verify_agent",
    "get_default_rules",
    "load_rules",
    "resolve_review_item",
    "run_verification_workflow",
    "verify_application",
]
