"""Agno 3.3 Workflow orchestrating deterministic + conditional LLM document verification."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from agno.workflow import Condition, Step, StepInput, StepOutput, Workflow

from agents.doc_verify.agent import (
    ReasoningExecutionOutput,
    run_ambiguous_discrepancy_reasoning,
)
from agents.doc_verify.guards import enforce_deterministic_lock, sanitize_llm_report
from agents.doc_verify.schemas.input import ApplicationContext
from agents.doc_verify.schemas.output import (
    AmbiguousDiscrepancy,
    CompletenessSummary,
    CrossDocumentCheck,
    DocumentVerificationSummary,
    HumanReviewItem,
    VerificationIssue,
    VerificationResult,
)
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.services.decision_engine import (
    compute_decision,
    compute_overall_confidence,
    evaluate_financial_analysis_readiness,
    summarize_issue_counts,
    update_document_summaries,
)
from agents.doc_verify.validators.completeness import run_completeness_checks
from agents.doc_verify.validators.cross_document import run_cross_document_validation
from agents.doc_verify.validators.format_validators import (
    validate_aadhaar_value,
    validate_document_dates_and_amounts,
    validate_gstin_value,
    validate_ifsc_value,
    validate_pan_value,
    validate_udyam_value,
)
from agents.doc_verify.validators.quality_validators import (
    canonical_doc_type,
    run_quality_checks,
)
from config.settings import PlatformSettings
from shared.hashing import compute_snapshot_hash
from shared.security.output_guard import (
    DEFAULT_EXTERNAL_NOTICE,
    verify_source_immutability,
)
from shared.security.prompt_injection_guard import scan_document_fields


@dataclass
class _WorkflowState:
    context: ApplicationContext
    rules: ValidationRuleSet
    settings: PlatformSettings
    verification_id: str
    idempotency_key: str
    enable_llm: bool
    started_at: float
    source_snapshot_hash: str
    prompt_injection_flags: list[str] = field(default_factory=list)
    issues: list[VerificationIssue] = field(default_factory=list)
    locked_deterministic_issues: list[VerificationIssue] = field(default_factory=list)
    review_items: list[HumanReviewItem] = field(default_factory=list)
    doc_summaries: dict[str, DocumentVerificationSummary] = field(default_factory=dict)
    completeness: CompletenessSummary | None = None
    cross_checks: list[CrossDocumentCheck] = field(default_factory=list)
    ambiguous: list[AmbiguousDiscrepancy] = field(default_factory=list)
    reasoning_output: ReasoningExecutionOutput | None = None
    final_result: VerificationResult | None = None
    issue_counter: list[int] = field(default_factory=lambda: [0])


def build_verification_workflow(state: _WorkflowState) -> Workflow:
    """Construct the Agno `Workflow` with conditional LLM reasoning."""

    def step_security_scan(_: StepInput) -> StepOutput:
        flags: list[str] = []
        for doc in state.context.documents:
            f_text, _ = scan_document_fields(
                doc.raw_text_preview or "", field_prefix=f"{doc.document_id}.raw_text"
            )
            f_payload, _ = scan_document_fields(
                doc.extracted_payload, field_prefix=f"{doc.document_id}.payload"
            )
            f_name, _ = scan_document_fields(
                doc.file_name, field_prefix=f"{doc.document_id}.file_name"
            )
            flags.extend(f_text + f_payload + f_name)
        state.prompt_injection_flags = flags
        return StepOutput(content={"prompt_injection_flags": len(flags)})

    def step_deterministic_validation(_: StepInput) -> StepOutput:
        ctx = state.context.model_copy(deep=True)
        rules = state.rules
        counter = state.issue_counter

        q_issues, q_reviews, summaries = run_quality_checks(ctx.documents, rules, counter)
        state.issues.extend(q_issues)
        state.review_items.extend(q_reviews)
        state.doc_summaries = summaries

        completeness, comp_issues = run_completeness_checks(
            ctx, rules, state.doc_summaries, counter
        )
        state.completeness = completeness
        state.issues.extend(comp_issues)

        borrower = ctx.borrower
        if borrower.pan_number:
            state.issues.extend(
                validate_pan_value(
                    borrower.pan_number, document_id=None, counter=counter, allow_masked=False
                )
            )
        if borrower.gstin:
            state.issues.extend(
                validate_gstin_value(
                    borrower.gstin,
                    document_id=None,
                    counter=counter,
                    expected_pan=borrower.pan_number,
                )
            )
        if borrower.ifsc_code:
            state.issues.extend(
                validate_ifsc_value(borrower.ifsc_code, document_id=None, counter=counter)
            )
        if borrower.udyam_number:
            state.issues.extend(
                validate_udyam_value(borrower.udyam_number, document_id=None, counter=counter)
            )

        for doc in ctx.documents:
            canon = canonical_doc_type(doc.doc_type)
            fmap = doc.get_field_map()
            if canon == "PAN" or "pan_number" in fmap:
                state.issues.extend(
                    validate_pan_value(
                        fmap.get("pan_number"),
                        document_id=doc.document_id,
                        counter=counter,
                        allow_masked=(canon == "ITR"),
                    )
                )
            if canon in ("GST_REGISTRATION", "GST_RETURN") or "gstin" in fmap:
                state.issues.extend(
                    validate_gstin_value(
                        fmap.get("gstin"),
                        document_id=doc.document_id,
                        counter=counter,
                        expected_pan=borrower.pan_number,
                    )
                )
            if canon == "BANK_STATEMENT" or "ifsc_code" in fmap:
                state.issues.extend(
                    validate_ifsc_value(
                        fmap.get("ifsc_code"), document_id=doc.document_id, counter=counter
                    )
                )
            if canon == "UDYAM_CERT" or "udyam_number" in fmap:
                state.issues.extend(
                    validate_udyam_value(
                        fmap.get("udyam_number"), document_id=doc.document_id, counter=counter
                    )
                )
            if canon == "AADHAAR" or "aadhaar_masked" in fmap:
                state.issues.extend(
                    validate_aadhaar_value(
                        fmap.get("aadhaar_masked"), document_id=doc.document_id, counter=counter
                    )
                )
            state.issues.extend(
                validate_document_dates_and_amounts(
                    document_id=doc.document_id,
                    doc_type=canon,
                    fields=fmap,
                    rules=rules,
                    counter=counter,
                )
            )

        x_checks, x_issues, ambiguous, x_reviews = run_cross_document_validation(
            ctx, rules, counter
        )
        state.cross_checks = x_checks
        state.issues.extend(x_issues)
        state.ambiguous = ambiguous
        state.review_items.extend(x_reviews)

        state.locked_deterministic_issues = [i.model_copy(deep=True) for i in state.issues]
        return StepOutput(
            content={
                "deterministic_issues": len(state.issues),
                "ambiguous_discrepancies": len(state.ambiguous),
            }
        )

    def should_run_llm(_: StepInput) -> bool:
        return bool(state.enable_llm and state.ambiguous)

    async def step_llm_reasoning(_: StepInput) -> StepOutput:
        reasoning_out = await run_ambiguous_discrepancy_reasoning(
            settings=state.settings,
            application_id=state.context.application_id,
            discrepancies=state.ambiguous,
            deterministic_issues=state.locked_deterministic_issues,
        )
        safe_report, scrub_warnings = sanitize_llm_report(
            reasoning_out.report, state.rules.external_verification
        )
        if scrub_warnings:
            state.prompt_injection_flags.extend(scrub_warnings)
        state.reasoning_output = ReasoningExecutionOutput(
            report=safe_report,
            provider=reasoning_out.provider,
            model=reasoning_out.model,
            fallback_used=reasoning_out.fallback_used,
            fallback_reason=reasoning_out.fallback_reason,
        )
        return StepOutput(
            content={
                "llm_provider": reasoning_out.provider,
                "fallback_used": reasoning_out.fallback_used,
                "assessments": len(safe_report.discrepancy_assessments),
            }
        )

    def step_enforce_and_decide(_: StepInput) -> StepOutput:
        verify_source_immutability(
            state.source_snapshot_hash, state.context.model_dump(mode="json")
        )
        enforce_deterministic_lock(state.locked_deterministic_issues, state.issues)

        llm_report = state.reasoning_output.report if state.reasoning_output else None
        if llm_report and llm_report.discrepancy_assessments:
            assessment_map = {a.discrepancy_id: a for a in llm_report.discrepancy_assessments}
            disc_by_field = {d.field_name: d.discrepancy_id for d in state.ambiguous}
            for iss in state.issues:
                disc_id = disc_by_field.get(iss.field_name or "")
                if disc_id and disc_id in assessment_map:
                    a = assessment_map[disc_id]
                    iss.llm_analysis = (
                        f"[Advisory only — {a.risk_assessment.value}] {a.likely_explanation}"
                    )

        assert state.completeness is not None
        final_doc_summaries = update_document_summaries(state.doc_summaries, state.issues)
        issue_counts = summarize_issue_counts(state.issues)
        decision = compute_decision(
            issues=state.issues,
            review_items=state.review_items,
            ambiguous=state.ambiguous,
            rules=state.rules,
        )
        handoff = evaluate_financial_analysis_readiness(
            application_id=state.context.application_id,
            borrower_id=state.context.borrower.borrower_id,
            verification_id=state.verification_id,
            decision=decision,
            completeness=state.completeness,
            issues=state.issues,
            document_summaries=final_doc_summaries,
            rules=state.rules,
        )
        overall_conf = compute_overall_confidence(final_doc_summaries, state.completeness)
        valid_docs = sum(1 for s in final_doc_summaries if s.status.value == "PASS")
        duration_ms = int((time.perf_counter() - state.started_at) * 1000)

        external_notice = (
            "Authorized external verification flags are enabled for configured providers."
            if state.rules.external_verification.any_enabled()
            else DEFAULT_EXTERNAL_NOTICE
        )

        result = VerificationResult(
            verification_id=state.verification_id,
            application_id=state.context.application_id,
            borrower_id=state.context.borrower.borrower_id,
            idempotency_key=state.idempotency_key,
            ruleset_version=state.rules.ruleset_version,
            decision=decision,
            financial_analysis_ready=handoff.ready,
            readiness_reason=handoff.readiness_reason,
            overall_confidence=overall_conf,
            total_documents=len(final_doc_summaries),
            valid_documents=valid_docs,
            issue_counts=issue_counts,
            document_summaries=final_doc_summaries,
            completeness_summary=state.completeness,
            issues=state.issues,
            cross_document_checks=state.cross_checks,
            ambiguous_discrepancies=state.ambiguous,
            human_review_items=state.review_items,
            llm_reasoning=llm_report,
            handoff_payload=handoff,
            external_verification_notice=external_notice,
            prompt_injection_flags=sorted(set(state.prompt_injection_flags)),
            source_snapshot_hash=state.source_snapshot_hash,
            deterministic_lock_verified=True,
            llm_provider=state.reasoning_output.provider if state.reasoning_output else None,
            llm_model=state.reasoning_output.model if state.reasoning_output else None,
            llm_fallback_used=(
                state.reasoning_output.fallback_used if state.reasoning_output else False
            ),
            llm_fallback_reason=(
                state.reasoning_output.fallback_reason if state.reasoning_output else None
            ),
            duration_ms=duration_ms,
        )
        state.final_result = result
        return StepOutput(content=result.model_dump(mode="json"))

    return Workflow(
        name="MSMEDocumentVerificationWorkflow",
        description=(
            "Hybrid deterministic + conditional Agno LLM workflow for MSME loan "
            "document verification with strict non-override guardrails."
        ),
        telemetry=False,
        steps=[
            Step(
                name="security_prompt_injection_scan",
                executor=step_security_scan,
                description="Scan untrusted OCR text and filenames for OWASP LLM01 directives.",
            ),
            Step(
                name="deterministic_validation_suite",
                executor=step_deterministic_validation,
                description="Run format, quality, completeness, and cross-document validators.",
            ),
            Condition(
                name="conditional_llm_ambiguity_reasoning",
                evaluator=should_run_llm,
                steps=[
                    Step(
                        name="agno_reasoning_agent",
                        executor=step_llm_reasoning,
                        description="Invoke Agno Agent strictly on ambiguous discrepancies.",
                    )
                ],
                description="Run LLM reasoning only when ambiguous discrepancies exist.",
            ),
            Step(
                name="enforce_locks_and_decide",
                executor=step_enforce_and_decide,
                description="Verify immutability & deterministic lock; produce final decision.",
            ),
        ],
    )


async def run_verification_workflow(
    *,
    context: ApplicationContext,
    rules: ValidationRuleSet,
    settings: PlatformSettings,
    idempotency_key: str,
    enable_llm: bool | None = None,
) -> VerificationResult:
    """Execute the full Agno verification workflow and return typed `VerificationResult`."""
    snapshot_hash = compute_snapshot_hash(context.model_dump(mode="json"))
    state = _WorkflowState(
        context=context.model_copy(deep=True),
        rules=rules,
        settings=settings,
        verification_id=f"DOCVER_{uuid.uuid4().hex[:12].upper()}",
        idempotency_key=idempotency_key,
        enable_llm=(settings.enable_llm_reasoning if enable_llm is None else enable_llm),
        started_at=time.perf_counter(),
        source_snapshot_hash=snapshot_hash,
    )
    workflow = build_verification_workflow(state)
    await workflow.arun(input={"application_id": context.application_id})
    if state.final_result is None:
        raise RuntimeError(
            "Verification workflow completed without producing a VerificationResult."
        )
    return state.final_result
