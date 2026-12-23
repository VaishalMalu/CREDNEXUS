"""Four-stage native Agno Workflow for Document Verification (`doc_verify`)."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field

from agno.workflow import StepInput, StepOutput

from agents.doc_verify.schemas import (
    ApplicationContext,
    LLMReasoningReport,
    ValidationRuleSet,
    VerificationResult,
)
from agents.doc_verify.steps.deterministic import (
    DeterministicValidationOutput,
    run_deterministic_validation,
)
from agents.doc_verify.steps.finalization import finalize_verification_result
from agents.doc_verify.steps.reasoning import run_discrepancy_reasoning
from agents.doc_verify.steps.security import scan_application_documents
from config import PlatformSettings
from infrastructure.audit import compute_snapshot_hash
from orchestration.lifecycle import ReasoningRunResult, build_four_stage_workflow

logger = logging.getLogger(__name__)


@dataclass
class DocVerifyWorkflowState:
    """Mutable workflow state scoped to a single verification execution."""

    context: ApplicationContext
    rules: ValidationRuleSet
    settings: PlatformSettings
    verification_id: str
    idempotency_key: str
    enable_llm: bool
    started_at: float
    source_snapshot_hash: str
    prompt_injection_flags: list[str] = field(default_factory=list)
    deterministic: DeterministicValidationOutput | None = None
    reasoning: ReasoningRunResult[LLMReasoningReport] | None = None
    result: VerificationResult | None = None
    counter: list[int] = field(default_factory=lambda: [0])


async def run_verification_workflow(
    *,
    context: ApplicationContext,
    rules: ValidationRuleSet,
    settings: PlatformSettings,
    idempotency_key: str,
    enable_llm: bool | None = None,
) -> VerificationResult:
    """Execute the standardized 4-stage Agno Workflow for document verification."""
    from agents.doc_verify.agent import build_doc_verify_agent

    state = DocVerifyWorkflowState(
        context=context.model_copy(deep=True),
        rules=rules,
        settings=settings,
        verification_id=f"DOCVER_{uuid.uuid4().hex[:12].upper()}",
        idempotency_key=idempotency_key,
        enable_llm=settings.enable_llm_reasoning if enable_llm is None else enable_llm,
        started_at=time.perf_counter(),
        source_snapshot_hash=compute_snapshot_hash(context.model_dump(mode="json")),
    )

    def security_scan(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        flags = scan_application_documents(state.context)
        state.prompt_injection_flags.extend(flags)
        logger.info(
            "[doc_verify_agent] step=security_scan app_id=%s docs=%d flags=%d duration_ms=%d",
            state.context.application_id,
            len(state.context.documents),
            len(flags),
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"flags": len(flags)})

    def deterministic_validation(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        det = run_deterministic_validation(state.context, state.rules, state.counter)
        state.deterministic = det
        logger.info(
            "[doc_verify_agent] step=deterministic_validation app_id=%s issues=%d ambiguous=%d "
            "review_items=%d completeness=%.1f%% duration_ms=%d",
            state.context.application_id,
            len(det.issues),
            len(det.ambiguous),
            len(det.review_items),
            det.completeness.completeness_pct if det.completeness else 0.0,
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"issues": len(det.issues), "ambiguous": len(det.ambiguous)})

    async def conditional_reasoning(_: StepInput) -> StepOutput:
        assert state.deterministic is not None
        step_t0 = time.perf_counter()
        reasoning, warnings = await run_discrepancy_reasoning(
            settings=state.settings,
            agent_builder=lambda cfg, model: build_doc_verify_agent(cfg, model=model),
            application_id=state.context.application_id,
            discrepancies=state.deterministic.ambiguous,
            deterministic_issues=state.deterministic.locked_issues,
            external_flags=state.rules.external_verification,
        )
        state.prompt_injection_flags.extend(warnings)
        state.reasoning = reasoning
        logger.info(
            "[doc_verify_agent] step=agno_reasoning_agent app_id=%s provider=%s model=%s "
            "fallback=%s warnings=%d duration_ms=%d",
            state.context.application_id,
            reasoning.provider,
            reasoning.model,
            reasoning.fallback_used,
            len(warnings),
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"provider": reasoning.provider, "fallback": reasoning.fallback_used})

    def enforce_and_decide(_: StepInput) -> StepOutput:
        assert state.deterministic is not None and state.deterministic.completeness is not None
        step_t0 = time.perf_counter()
        det = state.deterministic
        result = finalize_verification_result(
            verification_id=state.verification_id,
            idempotency_key=state.idempotency_key,
            context=state.context,
            rules=state.rules,
            source_snapshot_hash=state.source_snapshot_hash,
            started_at=state.started_at,
            locked_issues=det.locked_issues,
            issues=det.issues,
            review_items=det.review_items,
            doc_summaries=det.doc_summaries,
            completeness=det.completeness,
            cross_checks=det.cross_checks,
            ambiguous=det.ambiguous,
            prompt_injection_flags=state.prompt_injection_flags,
            reasoning=state.reasoning,
        )
        state.result = result
        logger.info(
            "[doc_verify_agent] step=enforce_and_decide app_id=%s verification_id=%s decision=%s "
            "ready=%s issue_counts=%s llm_ran=%s duration_ms=%d total_ms=%d",
            state.context.application_id,
            state.verification_id,
            result.decision.value,
            result.financial_analysis_ready,
            result.issue_counts,
            state.reasoning is not None,
            int((time.perf_counter() - step_t0) * 1000),
            result.duration_ms,
        )
        return StepOutput(content=result.model_dump(mode="json"))

    workflow = build_four_stage_workflow(
        name="MSMEDocumentVerificationWorkflow",
        description="Hybrid deterministic + conditional Agno LLM verification workflow.",
        security_step=security_scan,
        deterministic_step=deterministic_validation,
        should_run_reasoning=lambda _: bool(
            state.enable_llm and state.deterministic and state.deterministic.ambiguous
        ),
        reasoning_step=conditional_reasoning,
        finalization_step=enforce_and_decide,
        deterministic_step_name="deterministic_validation",
        reasoning_step_name="agno_reasoning_agent",
        finalization_step_name="enforce_and_decide",
    )
    await workflow.arun(input={"application_id": context.application_id})
    if state.result is None:
        raise RuntimeError("Verification workflow completed without producing a result.")
    return state.result
