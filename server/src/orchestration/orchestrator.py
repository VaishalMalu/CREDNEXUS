"""Unified Agno Orchestrator coordinating CredNexus specialist agents."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from agents.cashflow_analysis import CashFlowAnalysisAgent
from agents.doc_verify import DocVerifyAgent, verify_application
from agents.doc_verify.schemas import (
    ApplicationContext,
    VerificationResult,
    VerifyApplicationRequest,
)
from config import PlatformSettings
from orchestration.contract import (
    A2AMessage,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)
from orchestration.models import (
    AGNO_AVAILABLE,
    build_agno_orchestrator_team,
    build_agno_workflow,
)
from orchestration.tool_registry import GLOBAL_TOOL_REGISTRY

try:
    from agno.workflow import Step as AgnoStep  # type: ignore
except ImportError:
    AgnoStep = None  # type: ignore[assignment]

MAX_ORCHESTRATOR_HOPS = 12

PIPELINE_ORDER: list[str] = [
    "doc_verify_agent",
    "cashflow_agent",
]

ALL_AGENT_NAMES: list[str] = list(PIPELINE_ORDER)

DELTA_AFFECTED_AGENTS: dict[str, set[str]] = {
    "all": set(PIPELINE_ORDER),
    "documents": {"doc_verify_agent", "cashflow_agent"},
    "gst_reconciliation": {"cashflow_agent"},
    "bank_statement_analysis": {"cashflow_agent"},
    "financial_spreading": {"cashflow_agent"},
}


class UnderwritingRunConfig(BaseModel):
    case_id: str
    borrower_id: str
    changed_modules: list[str] = Field(default_factory=list)
    loop_no: int = 0
    trigger: str = "initial_underwriting"


def build_underwriting_team(agents: dict[str, Any]) -> Any | None:
    """Assemble a single Agno ``Team`` across all registered CredNexus specialist agents."""
    members: list[Any] = []
    for name in ALL_AGENT_NAMES:
        member = agents.get(name)
        if member is None:
            continue
        agno_member = getattr(member, "agno_agent", member)
        if agno_member is not None:
            members.append(agno_member)
    return build_agno_orchestrator_team(
        members=members,
        name="CredNexusAgnoTeam",
        instructions=(
            "Coordinate all registered CredNexus specialist agents over deterministic tools "
            "and shared case state without altering computed numbers."
        ),
    )


def build_underwriting_workflow(agents: dict[str, Any]) -> Any | None:
    """Build an Agno ``Workflow`` across the active pipeline agents."""
    if not AGNO_AVAILABLE or AgnoStep is None:
        return None

    steps: list[Any] = []
    for agent_name in PIPELINE_ORDER:
        specialist = agents.get(agent_name)
        agno_agent = getattr(specialist, "agno_agent", None)
        if agno_agent is None:
            continue
        steps.append(
            AgnoStep(
                name=agent_name,
                agent=agno_agent,
                description=f"Execute {agent_name} stage in CredNexus underwriting pipeline.",
            )
        )
    if not steps:
        return None
    return build_agno_workflow(
        name="CredNexusUnderwritingWorkflow",
        description="MSME loan underwriting workflow with deterministic calculators and Agno agents.",
        steps=steps,
    )


class MasterUnderwritingOrchestrator:
    """Single Agno orchestrator coordinating all active CredNexus specialist agents."""

    def __init__(self) -> None:
        self.doc_verify_agent = DocVerifyAgent()
        self.cashflow_agent = CashFlowAnalysisAgent()
        self.agents: dict[str, Any] = {
            "doc_verify_agent": self.doc_verify_agent,
            "cashflow_agent": self.cashflow_agent,
        }
        self.all_agents: dict[str, Any] = dict(self.agents)
        self.agno_team = build_underwriting_team(self.all_agents)
        self.agno_workflow = build_underwriting_workflow(self.agents)
        self.tool_registry = GLOBAL_TOOL_REGISTRY

    def resolve_affected_agents(self, changed_modules: list[str] | None) -> set[str]:
        if not changed_modules:
            return set(PIPELINE_ORDER)
        affected: set[str] = set()
        for mod in changed_modules:
            affected |= DELTA_AFFECTED_AGENTS.get(mod, set(PIPELINE_ORDER))
        return affected

    async def run_doc_verify(
        self,
        request: VerifyApplicationRequest,
        *,
        store: Any,
        settings: PlatformSettings | None = None,
    ) -> VerificationResult:
        """Delegate document verification through the centralized orchestrator."""
        return await verify_application(request, store=store, settings=settings)

    async def run_agno_team(self, prompt: str) -> Any:
        """Dispatch a coordinated request directly to the unified Agno Team."""
        if self.agno_team is None:
            raise RuntimeError("Agno Team is unavailable; ensure agno is installed.")
        return await self.agno_team.arun(prompt)

    def _record_skipped(
        self,
        blackboard: SharedCaseBlackboard,
        *,
        agent_name: str,
        case_id: str,
        reason: str,
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        now = datetime.now(UTC)
        payload: dict[str, Any] = {"reason": reason}
        if extra_payload:
            payload.update(extra_payload)
        blackboard.execution_history.append(
            AgentExecutionResult(
                agent_id=self.agents[agent_name].agent_id,
                agent_name=agent_name,
                case_id=case_id,
                execution_id=f"SKIP_{uuid.uuid4().hex[:10].upper()}",
                status=AgentExecutionStatus.SKIPPED_UNCHANGED,
                output_payload=payload,
                started_at=now,
                ended_at=now,
                duration_ms=0,
                model_provider="delta_engine",
                model_name="skipped_unchanged",
            )
        )

    async def run_case(
        self,
        *,
        case_id: str,
        borrower_id: str,
        context: dict[str, Any],
        existing_blackboard: SharedCaseBlackboard | None = None,
        changed_modules: list[str] | None = None,
        loop_no: int = 0,
        trigger: str = "initial_underwriting",
        enforce_doc_verify_gate: bool = True,
        parallel_agents: bool = False,
    ) -> SharedCaseBlackboard:
        correlation_id = f"CORR_{uuid.uuid4().hex[:10].upper()}"
        blackboard = existing_blackboard or SharedCaseBlackboard(
            case_id=case_id,
            borrower_id=borrower_id,
            correlation_id=correlation_id,
            loop_no=loop_no,
            borrower_profile=context["borrower"],
        )
        blackboard.loop_no = loop_no
        blackboard.correlation_id = correlation_id

        # Seed any pre-computed doc_verify result into the blackboard for readiness gating.
        pre_result = context.get("doc_verify_result")
        if isinstance(pre_result, VerificationResult):
            blackboard.extracted_fields["doc_verify_result"] = pre_result.model_dump(mode="json")
            blackboard.extracted_fields["doc_verify_handoff"] = (
                pre_result.handoff_payload.model_dump(mode="json")
            )
            blackboard.extracted_fields["financial_analysis_ready"] = (
                pre_result.financial_analysis_ready
            )
        elif isinstance(pre_result, dict) and "financial_analysis_ready" in pre_result:
            blackboard.extracted_fields["doc_verify_result"] = pre_result
            blackboard.extracted_fields["financial_analysis_ready"] = bool(
                pre_result["financial_analysis_ready"]
            )

        affected = self.resolve_affected_agents(changed_modules)
        hops = 0
        logger.info(
            "[orchestrator] start case_id=%s corr_id=%s trigger=%s loop=%d affected=%s gate=%s parallel=%s",
            case_id,
            correlation_id,
            trigger,
            loop_no,
            sorted(affected),
            enforce_doc_verify_gate,
            parallel_agents,
        )

        # Parallel branch: Agent 1 (doc_verify_agent) & Agent 2 (cashflow_agent) run concurrently
        # when gating is disabled and both are eligible (matches dual-agent test report flow).
        has_doc_verify_input = isinstance(
            context.get("doc_verify_context"), ApplicationContext
        ) or context.get("doc_verify_store") is not None
        if (
            parallel_agents
            and not enforce_doc_verify_gate
            and "doc_verify_agent" in affected
            and "cashflow_agent" in affected
            and has_doc_verify_input
        ):
            msg_type = "DELTA_RECALC" if changed_modules else "INVESTIGATION_REQUEST"
            for agent_name in PIPELINE_ORDER:
                hops += 1
                logger.info(
                    "[orchestrator] dispatch hop=%d agent=%s case_id=%s msg_type=%s mode=parallel",
                    hops,
                    agent_name,
                    case_id,
                    msg_type,
                )
                blackboard.a2a_messages.append(
                    A2AMessage(
                        message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                        correlation_id=correlation_id,
                        case_id=case_id,
                        sender_agent="orchestrator",
                        recipient_agent=agent_name,
                        message_type=msg_type,
                        payload={"loop_no": loop_no, "trigger": trigger, "hop": hops, "mode": "parallel"},
                    )
                )

            results = await asyncio.gather(
                *[
                    self.agents[agent_name].run_with_contract(
                        case_id=case_id,
                        borrower_id=borrower_id,
                        correlation_id=correlation_id,
                        loop_no=loop_no,
                        trigger=trigger,
                        blackboard=blackboard,
                        context=context,
                    )
                    for agent_name in PIPELINE_ORDER
                ]
            )
            for agent_name, res in zip(PIPELINE_ORDER, results, strict=True):
                blackboard.execution_history.append(res)
                logger.info(
                    "[orchestrator] finished agent=%s case_id=%s status=%s duration_ms=%d findings=%d model=%s/%s",
                    agent_name,
                    case_id,
                    res.status.value,
                    res.duration_ms,
                    len(res.findings),
                    res.model_provider,
                    res.model_name,
                )

            logger.info(
                "[orchestrator] complete case_id=%s corr_id=%s steps=%d a2a_messages=%d mode=parallel",
                case_id,
                correlation_id,
                len(blackboard.execution_history),
                len(blackboard.a2a_messages),
            )
            return blackboard

        for agent_name in PIPELINE_ORDER:
            if hops >= MAX_ORCHESTRATOR_HOPS:
                logger.warning("[orchestrator] max_hops=%d reached case_id=%s", MAX_ORCHESTRATOR_HOPS, case_id)
                break

            if agent_name not in affected:
                reason = f"Unchanged during delta recalculation ({changed_modules})"
                logger.info("[orchestrator] skip agent=%s case_id=%s reason=%s", agent_name, case_id, reason)
                self._record_skipped(
                    blackboard,
                    agent_name=agent_name,
                    case_id=case_id,
                    reason=reason,
                )
                continue

            if agent_name == "doc_verify_agent":
                has_doc_verify_input = isinstance(
                    context.get("doc_verify_context"), ApplicationContext
                ) or context.get("doc_verify_store") is not None
                if not has_doc_verify_input:
                    logger.info(
                        "[orchestrator] skip agent=%s case_id=%s reason=no_doc_verify_snapshot",
                        agent_name,
                        case_id,
                    )
                    self._record_skipped(
                        blackboard,
                        agent_name=agent_name,
                        case_id=case_id,
                        reason="No document verification snapshot supplied",
                    )
                    continue

            if (
                agent_name == "cashflow_agent"
                and enforce_doc_verify_gate
                and blackboard.extracted_fields.get("financial_analysis_ready") is False
            ):
                doc_res = blackboard.extracted_fields.get("doc_verify_result") or {}
                gate_reason = str(
                    doc_res.get("readiness_reason")
                    or "Document verification gate blocked financial analysis."
                )
                logger.info(
                    "[orchestrator] gate_blocked agent=%s blocked_by=doc_verify_agent case_id=%s reason=%s",
                    agent_name,
                    case_id,
                    gate_reason,
                )
                blackboard.a2a_messages.append(
                    A2AMessage(
                        message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                        correlation_id=correlation_id,
                        case_id=case_id,
                        sender_agent="orchestrator",
                        recipient_agent=agent_name,
                        message_type="READINESS_GATE_BLOCKED",
                        payload={
                            "blocked_by": "doc_verify_agent",
                            "readiness_reason": gate_reason,
                        },
                    )
                )
                self._record_skipped(
                    blackboard,
                    agent_name=agent_name,
                    case_id=case_id,
                    reason=gate_reason,
                    extra_payload={"blocked_by": "doc_verify_agent"},
                )
                continue

            hops += 1
            msg_type = "DELTA_RECALC" if changed_modules else "INVESTIGATION_REQUEST"
            logger.info(
                "[orchestrator] dispatch hop=%d agent=%s case_id=%s msg_type=%s",
                hops,
                agent_name,
                case_id,
                msg_type,
            )
            blackboard.a2a_messages.append(
                A2AMessage(
                    message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                    correlation_id=correlation_id,
                    case_id=case_id,
                    sender_agent="orchestrator",
                    recipient_agent=agent_name,
                    message_type=msg_type,
                    payload={"loop_no": loop_no, "trigger": trigger, "hop": hops},
                )
            )
            res = await self.agents[agent_name].run_with_contract(
                case_id=case_id,
                borrower_id=borrower_id,
                correlation_id=correlation_id,
                loop_no=loop_no,
                trigger=trigger,
                blackboard=blackboard,
                context=context,
            )
            blackboard.execution_history.append(res)
            logger.info(
                "[orchestrator] finished agent=%s case_id=%s status=%s duration_ms=%d findings=%d model=%s/%s",
                agent_name,
                case_id,
                res.status.value,
                res.duration_ms,
                len(res.findings),
                res.model_provider,
                res.model_name,
            )

        logger.info(
            "[orchestrator] complete case_id=%s corr_id=%s steps=%d a2a_messages=%d",
            case_id,
            correlation_id,
            len(blackboard.execution_history),
            len(blackboard.a2a_messages),
        )
        return blackboard


class PipelineLogCollector:
    """Scoped logging handler capturing live orchestrator and agent logs for UI test reports."""

    def __init__(self, logger_names: tuple[str, ...] = ("orchestration", "agents", "crednexus")) -> None:
        self._logger_names = logger_names
        self.entries: list[dict[str, str]] = []
        self._handler: logging.Handler | None = None

    def __enter__(self) -> PipelineLogCollector:
        collector = self

        class _ListHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                try:
                    msg = record.getMessage()
                except Exception:
                    msg = str(record.msg)
                collector.entries.append(
                    {
                        "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
                        "level": record.levelname,
                        "logger": record.name,
                        "message": msg,
                    }
                )

        handler = _ListHandler(level=logging.INFO)
        self._handler = handler
        for name in self._logger_names:
            logging.getLogger(name).addHandler(handler)
        return self

    def __exit__(self, *_: object) -> None:
        if self._handler is None:
            return
        for name in self._logger_names:
            logging.getLogger(name).removeHandler(self._handler)
        self._handler = None


def validate_agent_outputs(blackboard: SharedCaseBlackboard) -> tuple[list[dict[str, Any]], list[str]]:
    """Run deterministic Output Validation across Agent 1 (doc_verify) and Agent 2 (cashflow)."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []
    by_agent = {r.agent_name: r for r in blackboard.execution_history}

    # Agent 1: doc_verify_agent
    dv = by_agent.get("doc_verify_agent")
    if dv is None:
        checks.append({"check": "doc_verify_executed", "status": "FAIL", "detail": "Agent 1 did not run."})
        errors.append("doc_verify_agent missing from execution history.")
    elif dv.status == AgentExecutionStatus.SKIPPED_UNCHANGED:
        checks.append(
            {
                "check": "doc_verify_executed",
                "status": "SKIPPED",
                "detail": str((dv.output_payload or {}).get("reason") or "Skipped unchanged"),
            }
        )
    elif dv.status == AgentExecutionStatus.FAILED:
        checks.append({"check": "doc_verify_executed", "status": "FAIL", "detail": "; ".join(dv.errors) or "Failed"})
        errors.extend([f"doc_verify_agent: {e}" for e in dv.errors] or ["doc_verify_agent failed."])
    else:
        payload = dv.output_payload or {}
        decision = payload.get("decision")
        lock_ok = bool(payload.get("deterministic_lock_verified"))
        has_handoff = isinstance(payload.get("handoff_payload"), dict)
        has_completeness = isinstance(payload.get("completeness_summary"), dict)
        checks.append(
            {
                "check": "doc_verify_decision_valid",
                "status": "PASS" if decision in {"PASS", "MANUAL_REVIEW", "FAIL"} else "FAIL",
                "detail": f"decision={decision}, ready={payload.get('financial_analysis_ready')}",
            }
        )
        checks.append(
            {
                "check": "doc_verify_deterministic_lock",
                "status": "PASS" if lock_ok and has_handoff and has_completeness else "FAIL",
                "detail": f"lock={lock_ok}, handoff={has_handoff}, completeness={has_completeness}",
            }
        )
        if decision not in {"PASS", "MANUAL_REVIEW", "FAIL"}:
            errors.append(f"doc_verify_agent invalid decision: {decision}")
        if not (lock_ok and has_handoff and has_completeness):
            errors.append("doc_verify_agent failed lock/schema completeness check.")
        errors.extend([f"doc_verify_agent: {e}" for e in dv.errors])

    # Agent 2: cashflow_agent
    cf = by_agent.get("cashflow_agent")
    if cf is None:
        checks.append({"check": "cashflow_executed", "status": "FAIL", "detail": "Agent 2 did not run."})
        errors.append("cashflow_agent missing from execution history.")
    elif cf.status == AgentExecutionStatus.SKIPPED_UNCHANGED:
        checks.append(
            {
                "check": "cashflow_executed",
                "status": "SKIPPED",
                "detail": str((cf.output_payload or {}).get("reason") or "Skipped unchanged"),
            }
        )
    elif cf.status == AgentExecutionStatus.FAILED:
        checks.append({"check": "cashflow_executed", "status": "FAIL", "detail": "; ".join(cf.errors) or "Failed"})
        errors.extend([f"cashflow_agent: {e}" for e in cf.errors] or ["cashflow_agent failed."])
    else:
        payload = cf.output_payload or {}
        lock_ok = bool(payload.get("deterministic_lock_verified"))
        has_metrics = isinstance(payload.get("metrics"), dict)
        data_quality = payload.get("data_quality")
        checks.append(
            {
                "check": "cashflow_metrics_present",
                "status": "PASS" if has_metrics and bool(data_quality) else "FAIL",
                "detail": f"data_quality={data_quality}, dscr_after={payload.get('dscr_after_proposed_loan')}",
            }
        )
        checks.append(
            {
                "check": "cashflow_deterministic_lock",
                "status": "PASS" if lock_ok else "FAIL",
                "detail": f"lock={lock_ok}, fallback={cf.fallback_level}",
            }
        )
        if not (has_metrics and bool(data_quality)):
            errors.append("cashflow_agent missing metrics or data_quality.")
        if not lock_ok:
            errors.append("cashflow_agent deterministic lock not verified.")
        errors.extend([f"cashflow_agent: {e}" for e in cf.errors])

    return checks, errors


def build_pipeline_test_report(
    *,
    blackboard: SharedCaseBlackboard,
    documents_summary: dict[str, Any],
    supabase_storage_status: dict[str, Any],
    logs: list[dict[str, str]],
    total_latency_ms: int,
    extra_errors: list[str] | None = None,
) -> dict[str, Any]:
    """Assemble the Final Test Report matching the Document Intake -> Dual-Agent -> Validation flow."""
    validation_checks, validation_errors = validate_agent_outputs(blackboard)
    all_errors = list(validation_errors) + list(extra_errors or [])
    has_fail = any(c["status"] == "FAIL" for c in validation_checks) or bool(all_errors)
    overall_status = "FAIL" if has_fail else "PASS"

    by_agent = {r.agent_name: r for r in blackboard.execution_history}
    dv = by_agent.get("doc_verify_agent")
    cf = by_agent.get("cashflow_agent")
    dv_payload = (dv.output_payload or {}) if dv else {}
    cf_payload = (cf.output_payload or {}) if cf else {}

    def _stage_status(run: AgentExecutionResult | None) -> str:
        if run is None:
            return "FAIL"
        if run.status == AgentExecutionStatus.FAILED:
            return "FAIL"
        if run.status == AgentExecutionStatus.SKIPPED_UNCHANGED:
            return "SKIPPED"
        return "PASS"

    ocr_counts = documents_summary.get("status_counts") or {}
    has_docs = int(documents_summary.get("total_documents") or 0) > 0
    ocr_failed = int(ocr_counts.get("FAILED") or 0) > 0

    return {
        "overall_status": overall_status,
        "correlation_id": blackboard.correlation_id,
        "case_id": blackboard.case_id,
        "generated_at": datetime.now(UTC).isoformat(),
        "latency": {
            "total_ms": total_latency_ms,
            "doc_verify_ms": dv.duration_ms if dv else 0,
            "cashflow_ms": cf.duration_ms if cf else 0,
            "parallel_mode": any(
                (m.payload or {}).get("mode") == "parallel" for m in blackboard.a2a_messages
            ),
        },
        "stages": [
            {
                "id": "intake",
                "label": "Document Intake API",
                "status": "PASS" if has_docs else "WARN",
                "detail": f"{documents_summary.get('total_documents', 0)} document(s) attached",
            },
            {
                "id": "ocr",
                "label": "OCR + Classification",
                "status": "FAIL" if ocr_failed else ("PASS" if has_docs else "WARN"),
                "detail": f"avg_conf={documents_summary.get('avg_ocr_confidence_pct', 0)}% · statuses={ocr_counts}",
            },
            {
                "id": "supabase",
                "label": "Supabase Storage",
                "status": str(supabase_storage_status.get("status") or "SKIPPED").upper(),
                "detail": str(supabase_storage_status.get("detail") or ""),
            },
            {
                "id": "agent_1",
                "label": "Agent 1 · doc_verify",
                "status": _stage_status(dv),
                "detail": (
                    f"decision={dv_payload.get('decision')} · ready={dv_payload.get('financial_analysis_ready')} · {dv.duration_ms}ms"
                    if dv and dv.status not in (AgentExecutionStatus.SKIPPED_UNCHANGED, AgentExecutionStatus.FAILED)
                    else (dv.status.value if dv else "MISSING")
                ),
            },
            {
                "id": "agent_2",
                "label": "Agent 2 · cashflow",
                "status": _stage_status(cf),
                "detail": (
                    f"quality={cf_payload.get('data_quality')} · dscr={cf_payload.get('dscr_after_proposed_loan')} · {cf.duration_ms}ms"
                    if cf and cf.status not in (AgentExecutionStatus.SKIPPED_UNCHANGED, AgentExecutionStatus.FAILED)
                    else (cf.status.value if cf else "MISSING")
                ),
            },
            {
                "id": "validation",
                "label": "Output Validation",
                "status": "FAIL" if any(c["status"] == "FAIL" for c in validation_checks) else "PASS",
                "detail": f"{sum(1 for c in validation_checks if c['status'] == 'PASS')}/{len(validation_checks)} checks passed",
            },
        ],
        "agents": {
            "doc_verify_agent": {
                "status": dv.status.value if dv else "MISSING",
                "duration_ms": dv.duration_ms if dv else 0,
                "model": f"{dv.model_provider}/{dv.model_name}" if dv else None,
                "fallback_level": dv.fallback_level if dv else None,
                "decision": dv_payload.get("decision"),
                "financial_analysis_ready": dv_payload.get("financial_analysis_ready"),
                "readiness_reason": dv_payload.get("readiness_reason"),
                "completeness_pct": (dv_payload.get("completeness_summary") or {}).get("completeness_pct"),
                "issue_counts": dv_payload.get("issue_counts"),
                "findings_count": len(dv.findings) if dv else 0,
                "errors": list(dv.errors) if dv else [],
            },
            "cashflow_agent": {
                "status": cf.status.value if cf else "MISSING",
                "duration_ms": cf.duration_ms if cf else 0,
                "model": f"{cf.model_provider}/{cf.model_name}" if cf else None,
                "fallback_level": cf.fallback_level if cf else None,
                "data_quality": cf_payload.get("data_quality"),
                "dscr_existing_only": cf_payload.get("dscr_existing_only"),
                "dscr_after_proposed_loan": cf_payload.get("dscr_after_proposed_loan"),
                "flags": cf_payload.get("flags") or [],
                "findings_count": len(cf.findings) if cf else 0,
                "errors": list(cf.errors) if cf else [],
            },
        },
        "output_validation": validation_checks,
        "errors": all_errors,
        "logs": logs[-200:],
    }


@lru_cache(maxsize=1)
def get_orchestrator() -> MasterUnderwritingOrchestrator:
    """Return cached singleton MasterUnderwritingOrchestrator."""
    return MasterUnderwritingOrchestrator()


__all__ = [
    "ALL_AGENT_NAMES",
    "DELTA_AFFECTED_AGENTS",
    "MAX_ORCHESTRATOR_HOPS",
    "PIPELINE_ORDER",
    "MasterUnderwritingOrchestrator",
    "PipelineLogCollector",
    "UnderwritingRunConfig",
    "build_pipeline_test_report",
    "build_underwriting_team",
    "build_underwriting_workflow",
    "get_orchestrator",
    "validate_agent_outputs",
]
