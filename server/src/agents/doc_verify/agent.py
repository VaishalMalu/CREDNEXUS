"""Document Verification Agent: Agno reasoning, workflow, guards, rules, and orchestration."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from agno.agent import Agent
from agno.workflow import Condition, Step, StepInput, StepOutput, Workflow

from agents.doc_verify.prompts import (
    REASONING_AGENT_INSTRUCTIONS,
    REASONING_AGENT_NAME,
    REASONING_AGENT_ROLE,
)
from agents.doc_verify.schemas import (
    SEVERITY_RANK,
    AmbiguousDiscrepancy,
    ApplicationContext,
    CompletenessSummary,
    CrossDocumentCheck,
    DocumentVerificationSummary,
    ExternalVerificationFlags,
    HumanReviewItem,
    IssueSeverity,
    LLMDiscrepancyAssessment,
    LLMReasoningReport,
    ReviewResolutionRequest,
    RuleOverridePatch,
    ValidationRuleSet,
    VerificationIssue,
    VerificationResult,
    VerifyApplicationRequest,
)
from agents.doc_verify.tools import DocumentVerificationToolkit
from agents.doc_verify.validators import (
    canonical_doc_type,
    compute_decision,
    compute_overall_confidence,
    evaluate_financial_analysis_readiness,
    run_completeness_checks,
    run_cross_document_validation,
    run_quality_checks,
    summarize_issue_counts,
    update_document_summaries,
    validate_aadhaar_value,
    validate_document_dates_and_amounts,
    validate_gstin_value,
    validate_ifsc_value,
    validate_pan_value,
    validate_udyam_value,
)
from config import PlatformSettings, load_yaml_config
from infrastructure.audit import AuditEvent, build_audit_event, compute_snapshot_hash
from infrastructure.exceptions import DeterministicLockViolationError
from infrastructure.security import (
    DEFAULT_EXTERNAL_NOTICE,
    default_agent_guardrails,
    mask_pii,
    scan_document_fields,
    scrub_authenticity_claims,
    verify_source_immutability,
    wrap_untrusted_payload,
)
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

logger = logging.getLogger(__name__)

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"


# ---------------------------------------------------------------------------
# Rules loading & runtime overrides
# ---------------------------------------------------------------------------
def load_rules(rules_path: str | Path | None = None) -> ValidationRuleSet:
    env_path = os.getenv("DOC_VERIFY_RULES_PATH", "").strip()
    target = Path(rules_path) if rules_path else (Path(env_path) if env_path else DEFAULT_RULES_PATH)
    return load_yaml_config(target, ValidationRuleSet)


@lru_cache(maxsize=1)
def get_default_rules() -> ValidationRuleSet:
    return load_rules()


def apply_rule_overrides(
    base_rules: ValidationRuleSet, overrides: RuleOverridePatch | None
) -> ValidationRuleSet:
    if overrides is None:
        return base_rules
    rules = base_rules.model_copy(deep=True)
    if overrides.ocr_confidence_min_pass is not None:
        rules.ocr_confidence.document_min_pass = overrides.ocr_confidence_min_pass
        rules.ocr_confidence.document_critical_min = min(
            rules.ocr_confidence.document_critical_min, overrides.ocr_confidence_min_pass
        )
    if overrides.fuzzy_auto_pass_threshold is not None:
        rules.fuzzy_matching.auto_pass_threshold = overrides.fuzzy_auto_pass_threshold
        rules.fuzzy_matching.exact_match_threshold = max(
            rules.fuzzy_matching.exact_match_threshold, overrides.fuzzy_auto_pass_threshold
        )
        rules.fuzzy_matching.manual_review_low_threshold = min(
            rules.fuzzy_matching.manual_review_low_threshold, overrides.fuzzy_auto_pass_threshold
        )
    if overrides.gst_vs_bank_mismatch_fail_pct is not None:
        rules.financial_tolerances.gst_vs_bank_mismatch_fail_pct = (
            overrides.gst_vs_bank_mismatch_fail_pct
        )
    if overrides.mode == "strict":
        rules.decision_policy.fail_on_high_count_at_least = 1
        rules.decision_policy.manual_review_on_medium_count_at_least = 1
    return rules


def compute_idempotency_key(
    *, context: ApplicationContext, rules: ValidationRuleSet, explicit_key: str | None = None
) -> str:
    if explicit_key and explicit_key.strip():
        return hashlib.sha256(
            f"{context.application_id}:{explicit_key.strip()}".encode("utf-8")
        ).hexdigest()
    doc_digests = sorted(
        [
            {
                "document_id": d.document_id,
                "version": d.current_version,
                "sha256": d.sha256 or "",
                "doc_type": d.doc_type,
                "status": d.processing_status,
                "ocr_confidence": d.ocr_confidence,
                "field_count": len(d.extracted_fields),
                "payload_hash": compute_snapshot_hash(d.extracted_payload),
            }
            for d in context.documents
        ],
        key=lambda item: item["document_id"],
    )
    return compute_snapshot_hash(
        {
            "application_id": context.application_id,
            "borrower_id": context.borrower.borrower_id,
            "ruleset_version": rules.ruleset_version,
            "rules_hash": hashlib.sha256(rules.model_dump_json().encode("utf-8")).hexdigest(),
            "documents": doc_digests,
            "gst_count": len(context.existing_gst_returns),
            "itr_count": len(context.existing_itr_records),
            "fs_count": len(context.existing_financial_statements),
        }
    )


# ---------------------------------------------------------------------------
# Post-LLM safety locks
# ---------------------------------------------------------------------------
def sanitize_llm_report(
    report: LLMReasoningReport, external_flags: ExternalVerificationFlags
) -> tuple[LLMReasoningReport, list[str]]:
    ext_enabled = external_flags.any_enabled()
    warnings: list[str] = []

    safe_exec, changed = scrub_authenticity_claims(
        report.executive_summary, external_apis_enabled=ext_enabled
    )
    if changed:
        warnings.append("executive_summary scrubbed for unverified authenticity claim")

    safe_assessments = []
    for item in report.discrepancy_assessments:
        exp, c1 = scrub_authenticity_claims(
            item.likely_explanation, external_apis_enabled=ext_enabled
        )
        step, c2 = scrub_authenticity_claims(
            item.suggested_verification_step, external_apis_enabled=ext_enabled
        )
        if c1 or c2:
            warnings.append(f"discrepancy {item.discrepancy_id} scrubbed")
        safe_assessments.append(
            item.model_copy(update={"likely_explanation": exp, "suggested_verification_step": step})
        )

    safe_notes = [
        scrub_authenticity_claims(n, external_apis_enabled=ext_enabled)[0]
        for n in report.uncertain_classification_notes
    ]
    safe_obs = [
        scrub_authenticity_claims(o, external_apis_enabled=ext_enabled)[0]
        for o in report.additional_risk_observations
    ]
    disclaimers = list(report.disclaimers or [])
    if not ext_enabled and not any(
        "not been verified" in d.lower() or "external" in d.lower() for d in disclaimers
    ):
        disclaimers.append(DEFAULT_EXTERNAL_NOTICE)

    return (
        report.model_copy(
            update={
                "executive_summary": safe_exec,
                "discrepancy_assessments": safe_assessments,
                "uncertain_classification_notes": safe_notes,
                "additional_risk_observations": safe_obs,
                "disclaimers": disclaimers,
            }
        ),
        warnings,
    )


def enforce_deterministic_lock(
    before_issues: list[VerificationIssue], after_issues: list[VerificationIssue]
) -> None:
    det_before = {i.issue_id: i for i in before_issues if i.is_deterministic}
    det_after = {i.issue_id: i for i in after_issues if i.is_deterministic}
    for issue_id, orig in det_before.items():
        if issue_id not in det_after:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} was dropped during reasoning stage."
            )
        curr = det_after[issue_id]
        if SEVERITY_RANK[curr.severity] < SEVERITY_RANK[orig.severity]:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} severity downgraded from "
                f"{orig.severity.value} to {curr.severity.value}."
            )
        if curr.rule_id != orig.rule_id or curr.document_id != orig.document_id:
            raise DeterministicLockViolationError(
                f"Deterministic issue {issue_id} metadata was mutated."
            )


# ---------------------------------------------------------------------------
# Agno Reasoning Agent (invoked only for ambiguous discrepancies)
# ---------------------------------------------------------------------------
@dataclass
class _ReasoningOutput:
    report: LLMReasoningReport
    provider: str
    model: str
    fallback_used: bool
    fallback_reason: str | None = None


def _build_fallback_report(
    discrepancies: list[AmbiguousDiscrepancy], *, reason: str = "deterministic_only_mode"
) -> LLMReasoningReport:
    assessments = [
        LLMDiscrepancyAssessment(
            discrepancy_id=d.discrepancy_id,
            likely_explanation=(
                f"Deterministic fallback ({reason}): ambiguous {d.category.lower()} variance on "
                f"'{d.field_name}' between '{d.left_value}' and '{d.right_value}'."
                + (f" Hint: {d.deterministic_hint}" if d.deterministic_hint else "")
            ),
            risk_assessment=IssueSeverity.MEDIUM,
            recommend_human_review=True,
            suggested_verification_step=(
                f"Manually inspect ({', '.join(d.document_ids[:4])}) to resolve '{d.field_name}'."
            ),
            confidence=0.5,
        )
        for d in discrepancies
    ]
    return LLMReasoningReport(
        executive_summary=(
            f"Deterministic fallback flagged {len(discrepancies)} ambiguous discrepancy(ies) "
            "for human review. No deterministic validation failures were modified."
            if discrepancies
            else "No ambiguous discrepancies required LLM reasoning."
        ),
        discrepancy_assessments=assessments,
        recommended_next_steps=(
            ["Resolve flagged human-in-the-loop review items before approval."]
            if discrepancies
            else ["Proceed per deterministic decision outcome."]
        ),
        disclaimers=[DEFAULT_EXTERNAL_NOTICE],
    )


def _coerce_report(raw: Any, discrepancies: list[AmbiguousDiscrepancy]) -> LLMReasoningReport:
    if isinstance(raw, LLMReasoningReport):
        return raw
    if isinstance(raw, dict):
        return LLMReasoningReport.model_validate(raw)
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("```"):
            text = "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("```"))
        return LLMReasoningReport.model_validate(json.loads(text.strip()))
    return _build_fallback_report(discrepancies, reason="unparseable_llm_output")


def build_doc_verify_agent(
    settings: PlatformSettings | None = None,
    *,
    model: Any | None = None,
) -> Agent:
    """Build the Agno ``Agent`` instance for document verification reasoning."""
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


async def _run_reasoning_agent(
    *,
    settings: PlatformSettings,
    application_id: str,
    discrepancies: list[AmbiguousDiscrepancy],
    deterministic_issues: list[VerificationIssue],
) -> _ReasoningOutput:
    def _fallback_factory() -> tuple[str, Any]:
        rep = _build_fallback_report(discrepancies, reason="deterministic_fallback")
        return rep.model_dump_json(), rep

    model, is_fb, fb_reason = build_agno_model(settings, fallback_factory=_fallback_factory)
    provider = str(getattr(model, "provider", None) or settings.llm_primary_provider)
    model_id = str(getattr(model, "id", None) or settings.llm_primary_model)

    if isinstance(model, DeterministicFallbackModel):
        return _ReasoningOutput(
            report=_build_fallback_report(discrepancies, reason=fb_reason or "deterministic_only"),
            provider=provider,
            model=model_id,
            fallback_used=is_fb,
            fallback_reason=fb_reason,
        )

    agent = build_doc_verify_agent(settings, model=model)
    payload = {
        "application_id": application_id,
        "locked_deterministic_issue_counts": summarize_issue_counts(deterministic_issues),
        "ambiguous_discrepancies": [
            json.loads(mask_pii(d.model_dump_json())) for d in discrepancies
        ],
    }
    prompt = (
        "Analyze ONLY the ambiguous discrepancies below. Do NOT override deterministic "
        "failures, modify source values, or claim official government verification.\n\n"
        f"{wrap_untrusted_payload(payload)}"
    )
    try:
        run_out = await asyncio.wait_for(agent.arun(prompt), timeout=settings.llm_timeout_seconds)
        return _ReasoningOutput(
            report=_coerce_report(getattr(run_out, "content", None), discrepancies),
            provider=provider,
            model=model_id,
            fallback_used=False,
        )
    except Exception as exc:  # noqa: BLE001 - explicit logged fallback
        reason = f"llm_runtime_fallback: {type(exc).__name__}"
        logger.warning("Reasoning agent fell back for %s (%s): %s", application_id, reason, exc)
        return _ReasoningOutput(
            report=_build_fallback_report(discrepancies, reason=reason),
            provider="deterministic_only",
            model="crednexus-deterministic-v1",
            fallback_used=True,
            fallback_reason=reason,
        )


# ---------------------------------------------------------------------------
# Agno 3.3 Verification Workflow
# ---------------------------------------------------------------------------
@dataclass
class _State:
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
    locked_issues: list[VerificationIssue] = field(default_factory=list)
    review_items: list[HumanReviewItem] = field(default_factory=list)
    doc_summaries: dict[str, DocumentVerificationSummary] = field(default_factory=dict)
    completeness: CompletenessSummary | None = None
    cross_checks: list[CrossDocumentCheck] = field(default_factory=list)
    ambiguous: list[AmbiguousDiscrepancy] = field(default_factory=list)
    reasoning: _ReasoningOutput | None = None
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
    snapshot_hash = compute_snapshot_hash(context.model_dump(mode="json"))
    st = _State(
        context=context.model_copy(deep=True),
        rules=rules,
        settings=settings,
        verification_id=f"DOCVER_{uuid.uuid4().hex[:12].upper()}",
        idempotency_key=idempotency_key,
        enable_llm=settings.enable_llm_reasoning if enable_llm is None else enable_llm,
        started_at=time.perf_counter(),
        source_snapshot_hash=snapshot_hash,
    )

    def scan_security(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        for doc in st.context.documents:
            for val, suffix in (
                (doc.raw_text_preview or "", "raw_text"),
                (doc.extracted_payload, "payload"),
                (doc.file_name, "file_name"),
            ):
                flags, _ = scan_document_fields(val, field_prefix=f"{doc.document_id}.{suffix}")
                st.prompt_injection_flags.extend(flags)
        logger.info(
            "[doc_verify_agent] step=security_scan app_id=%s docs=%d flags=%d duration_ms=%d",
            st.context.application_id,
            len(st.context.documents),
            len(st.prompt_injection_flags),
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"flags": len(st.prompt_injection_flags)})

    def run_deterministic(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        ctx = st.context.model_copy(deep=True)
        q_iss, q_rev, summaries = run_quality_checks(ctx.documents, st.rules, st.counter)
        st.issues.extend(q_iss)
        st.review_items.extend(q_rev)
        st.doc_summaries = summaries

        st.completeness, c_iss = run_completeness_checks(ctx, st.rules, st.doc_summaries, st.counter)
        st.issues.extend(c_iss)

        b = ctx.borrower
        if b.pan_number:
            st.issues.extend(validate_pan_value(b.pan_number, document_id=None, counter=st.counter))
        if b.gstin:
            st.issues.extend(
                validate_gstin_value(b.gstin, document_id=None, counter=st.counter, expected_pan=b.pan_number)
            )
        if b.ifsc_code:
            st.issues.extend(validate_ifsc_value(b.ifsc_code, document_id=None, counter=st.counter))
        if b.udyam_number:
            st.issues.extend(validate_udyam_value(b.udyam_number, document_id=None, counter=st.counter))

        for doc in ctx.documents:
            canon = canonical_doc_type(doc.doc_type)
            fmap = doc.get_field_map()
            if canon == "PAN" or "pan_number" in fmap:
                st.issues.extend(
                    validate_pan_value(
                        fmap.get("pan_number"),
                        document_id=doc.document_id,
                        counter=st.counter,
                        allow_masked=(canon == "ITR"),
                    )
                )
            if canon in ("GST_REGISTRATION", "GST_RETURN") or "gstin" in fmap:
                st.issues.extend(
                    validate_gstin_value(
                        fmap.get("gstin"),
                        document_id=doc.document_id,
                        counter=st.counter,
                        expected_pan=b.pan_number,
                    )
                )
            if canon == "BANK_STATEMENT" or "ifsc_code" in fmap:
                st.issues.extend(
                    validate_ifsc_value(fmap.get("ifsc_code"), document_id=doc.document_id, counter=st.counter)
                )
            if canon == "UDYAM_CERT" or "udyam_number" in fmap:
                st.issues.extend(
                    validate_udyam_value(fmap.get("udyam_number"), document_id=doc.document_id, counter=st.counter)
                )
            if canon == "AADHAAR" or "aadhaar_masked" in fmap:
                st.issues.extend(
                    validate_aadhaar_value(fmap.get("aadhaar_masked"), document_id=doc.document_id, counter=st.counter)
                )
            st.issues.extend(
                validate_document_dates_and_amounts(
                    document_id=doc.document_id,
                    doc_type=canon,
                    fields=fmap,
                    rules=st.rules,
                    counter=st.counter,
                )
            )

        st.cross_checks, x_iss, st.ambiguous, x_rev = run_cross_document_validation(
            ctx, st.rules, st.counter
        )
        st.issues.extend(x_iss)
        st.review_items.extend(x_rev)
        st.locked_issues = [i.model_copy(deep=True) for i in st.issues]
        logger.info(
            "[doc_verify_agent] step=deterministic_validation app_id=%s issues=%d ambiguous=%d review_items=%d completeness=%.1f%% duration_ms=%d",
            st.context.application_id,
            len(st.issues),
            len(st.ambiguous),
            len(st.review_items),
            st.completeness.completeness_pct if st.completeness else 0.0,
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"issues": len(st.issues), "ambiguous": len(st.ambiguous)})

    async def run_llm(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        out = await _run_reasoning_agent(
            settings=st.settings,
            application_id=st.context.application_id,
            discrepancies=st.ambiguous,
            deterministic_issues=st.locked_issues,
        )
        safe_report, warnings = sanitize_llm_report(out.report, st.rules.external_verification)
        st.prompt_injection_flags.extend(warnings)
        st.reasoning = _ReasoningOutput(
            report=safe_report,
            provider=out.provider,
            model=out.model,
            fallback_used=out.fallback_used,
            fallback_reason=out.fallback_reason,
        )
        logger.info(
            "[doc_verify_agent] step=agno_reasoning_agent app_id=%s provider=%s model=%s fallback=%s warnings=%d duration_ms=%d",
            st.context.application_id,
            out.provider,
            out.model,
            out.fallback_used,
            len(warnings),
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"provider": out.provider, "fallback": out.fallback_used})

    def enforce_and_decide(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        verify_source_immutability(st.source_snapshot_hash, st.context.model_dump(mode="json"))
        enforce_deterministic_lock(st.locked_issues, st.issues)

        llm_report = st.reasoning.report if st.reasoning else None
        if llm_report and llm_report.discrepancy_assessments:
            amap = {a.discrepancy_id: a for a in llm_report.discrepancy_assessments}
            dmap = {d.field_name: d.discrepancy_id for d in st.ambiguous}
            for iss in st.issues:
                did = dmap.get(iss.field_name or "")
                if did and did in amap:
                    a = amap[did]
                    iss.llm_analysis = f"[Advisory only — {a.risk_assessment.value}] {a.likely_explanation}"

        assert st.completeness is not None
        doc_sums = update_document_summaries(st.doc_summaries, st.issues)
        decision = compute_decision(
            issues=st.issues, review_items=st.review_items, ambiguous=st.ambiguous, rules=st.rules
        )
        handoff = evaluate_financial_analysis_readiness(
            application_id=st.context.application_id,
            borrower_id=st.context.borrower.borrower_id,
            verification_id=st.verification_id,
            decision=decision,
            completeness=st.completeness,
            issues=st.issues,
            document_summaries=doc_sums,
            rules=st.rules,
        )
        notice = (
            "Authorized external verification flags are enabled for configured providers."
            if st.rules.external_verification.any_enabled()
            else DEFAULT_EXTERNAL_NOTICE
        )
        st.result = VerificationResult(
            verification_id=st.verification_id,
            application_id=st.context.application_id,
            borrower_id=st.context.borrower.borrower_id,
            idempotency_key=st.idempotency_key,
            ruleset_version=st.rules.ruleset_version,
            decision=decision,
            financial_analysis_ready=handoff.ready,
            readiness_reason=handoff.readiness_reason,
            overall_confidence=compute_overall_confidence(doc_sums, st.completeness),
            total_documents=len(doc_sums),
            valid_documents=sum(1 for s in doc_sums if s.status.value == "PASS"),
            issue_counts=summarize_issue_counts(st.issues),
            document_summaries=doc_sums,
            completeness_summary=st.completeness,
            issues=st.issues,
            cross_document_checks=st.cross_checks,
            ambiguous_discrepancies=st.ambiguous,
            human_review_items=st.review_items,
            llm_reasoning=llm_report,
            handoff_payload=handoff,
            external_verification_notice=notice,
            prompt_injection_flags=sorted(set(st.prompt_injection_flags)),
            source_snapshot_hash=st.source_snapshot_hash,
            deterministic_lock_verified=True,
            llm_provider=st.reasoning.provider if st.reasoning else None,
            llm_model=st.reasoning.model if st.reasoning else None,
            llm_fallback_used=st.reasoning.fallback_used if st.reasoning else False,
            llm_fallback_reason=st.reasoning.fallback_reason if st.reasoning else None,
            duration_ms=int((time.perf_counter() - st.started_at) * 1000),
        )
        logger.info(
            "[doc_verify_agent] step=enforce_and_decide app_id=%s verification_id=%s decision=%s ready=%s issue_counts=%s llm_ran=%s duration_ms=%d total_ms=%d",
            st.context.application_id,
            st.verification_id,
            decision.value,
            handoff.ready,
            st.result.issue_counts,
            st.reasoning is not None,
            int((time.perf_counter() - step_t0) * 1000),
            st.result.duration_ms,
        )
        return StepOutput(content=st.result.model_dump(mode="json"))

    workflow = Workflow(
        name="MSMEDocumentVerificationWorkflow",
        description="Hybrid deterministic + conditional Agno LLM verification workflow.",
        telemetry=False,
        steps=[
            Step(name="security_scan", executor=scan_security),
            Step(name="deterministic_validation", executor=run_deterministic),
            Condition(
                name="conditional_llm_reasoning",
                evaluator=lambda _: bool(st.enable_llm and st.ambiguous),
                steps=[Step(name="agno_reasoning_agent", executor=run_llm)],
            ),
            Step(name="enforce_and_decide", executor=enforce_and_decide),
        ],
    )
    await workflow.arun(input={"application_id": context.application_id})
    if st.result is None:
        raise RuntimeError("Verification workflow completed without producing a result.")
    return st.result


# ---------------------------------------------------------------------------
# Public high-level helpers (store + idempotency + hash-chained audit)
# ---------------------------------------------------------------------------
async def _log_audit(
    store: Any,
    *,
    application_id: str,
    action: str,
    actor_type: str = "AGENT",
    actor_id: str = "doc_verify",
    borrower_id: str | None = None,
    verification_id: str | None = None,
    entity_ref: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    prev = await store.get_latest_audit_hash(application_id)
    event = build_audit_event(
        application_id=application_id,
        borrower_id=borrower_id,
        verification_id=verification_id,
        action=action,
        actor_type=actor_type,
        actor_id=actor_id,
        entity_ref=entity_ref,
        details=details,
        prev_event_hash=prev,
    )
    await store.append_audit_event(event)
    return event


async def verify_application(
    request: VerifyApplicationRequest,
    *,
    store: Any,
    settings: PlatformSettings | None = None,
    base_rules: ValidationRuleSet | None = None,
) -> VerificationResult:
    cfg = resolve_platform_settings(settings)
    rules = apply_rule_overrides(base_rules or get_default_rules(), request.rule_overrides)
    context = await store.get_application_context(request.application_id)
    key = compute_idempotency_key(context=context, rules=rules, explicit_key=request.idempotency_key)

    if cfg.idempotency_enabled and not request.force_reverify:
        cached = await store.get_by_idempotency_key(key)
        if cached is not None:
            await _log_audit(
                store,
                application_id=context.application_id,
                borrower_id=context.borrower.borrower_id,
                verification_id=cached.verification_id,
                action="VERIFICATION_IDEMPOTENT_REPLAY",
                actor_id=request.requested_by,
                details={"idempotency_key": key},
            )
            return cached.model_copy(update={"idempotent_replay": True})

    await _log_audit(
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
        await _log_audit(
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
        await _log_audit(
            store,
            application_id=context.application_id,
            borrower_id=context.borrower.borrower_id,
            verification_id=result.verification_id,
            action="SECURITY_PROMPT_INJECTION_OR_GUARD_FLAG",
            actor_type="GUARDRAIL",
            actor_id="prompt_and_output_guard",
            details={"flags": result.prompt_injection_flags[:20]},
        )
    await _log_audit(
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
    updated = await store.resolve_review_item(review_id, resolution)
    await _log_audit(
        store,
        application_id=updated.application_id,
        action="HUMAN_REVIEW_RESOLVED",
        actor_type="HUMAN_OFFICER",
        actor_id=resolution.reviewer_id,
        entity_ref=review_id,
        details={"field_name": updated.field_name, "review_status": updated.review_status},
    )
    return updated


_ISSUE_TO_FINDING_SEVERITY: dict[IssueSeverity, FindingSeverity] = {
    IssueSeverity.CRITICAL: FindingSeverity.CRITICAL,
    IssueSeverity.HIGH: FindingSeverity.HIGH,
    IssueSeverity.MEDIUM: FindingSeverity.MEDIUM,
    IssueSeverity.LOW: FindingSeverity.LOW,
}


class DocVerifyAgent(BaseUnderwritingAgent):
    """Standardized BaseUnderwritingAgent wrapper for the Document Verification workflow."""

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

        # Populate blackboard handoff for downstream agents (e.g. cashflow_agent)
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
        ended_at = datetime.now(UTC)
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
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=result.llm_provider or "deterministic_only",
            model_name=result.llm_model or DeterministicFallbackModel().id,
            fallback_level="explicit_fallback" if result.llm_fallback_used else "primary",
            input_hash=hash_payload(request.input_payload),
            output_hash=hash_payload({"verification_id": result.verification_id}),
        )
