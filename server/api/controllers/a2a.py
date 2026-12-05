"""Official A2A Protocol Controller (Agent Card Discovery + JSON-RPC 2.0)."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any

from litestar import Controller, Request, Response, get, post
from pydantic import ValidationError

from crednexus.agents.a2a_protocol import (
    GLOBAL_A2A_TASK_STORE,
    A2AProtocolMessage,
    AgentCapabilities,
    AgentCard,
    AgentSkill,
    Artifact,
    DataPart,
    JsonRpcError,
    JsonRpcRequest,
    JsonRpcResponse,
    TaskState,
    TextPart,
)
from crednexus.agents.orchestrator.master_orchestrator import MasterUnderwritingOrchestrator
from crednexus.agents.utcp_client import build_utcp_manual
from crednexus.shared.config import get_settings
from crednexus.shared.exceptions import NotFoundError
from crednexus.shared.security.prompt_injection_guard import scan_untrusted_text

logger = logging.getLogger(__name__)


def _build_agent_card(base_url: str) -> AgentCard:
    settings = get_settings()
    rpc_url = f"{base_url.rstrip('/')}{settings.a2a_rpc_path}"
    return AgentCard(
        name="CredNexus Underwriting Agent",
        description=(
            "Enterprise Agentic MSME Loan Underwriting Desk combining Agno 3.2, "
            "deterministic financial/policy engines, and full A2A task lifecycle."
        ),
        url=rpc_url,
        version="2.0.0",
        capabilities=AgentCapabilities(streaming=False, pushNotifications=False, stateTransitionHistory=True),
        skills=[
            AgentSkill(
                id="msme-underwriting-pipeline",
                name="MSME Underwriting Pipeline",
                description="Runs all 7 underwriting specialists (document, cashflow, fraud, credit risk, policy, structuring, CAM) over a borrower payload.",
                tags=["msme", "underwriting", "dscr", "nayak-mpbf", "cam"],
            ),
            AgentSkill(
                id="cashflow-dscr-analysis",
                name="Cash-Flow & Nayak MPBF Analysis",
                description="Computes DSCR, FOIR, GST-vs-Bank reconciliation, and CredNexus 20% turnover working capital cap.",
                tags=["cashflow", "dscr", "mpbf", "gst"],
            ),
            AgentSkill(
                id="fraud-roundtrip-detection",
                name="Circular Round-Trip Fraud Detection",
                description="Detects circular counterparty flows and cheque return anomalies across bank transactions.",
                tags=["fraud", "graph", "aml"],
            ),
        ],
    )


def _extract_case_context(params: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    message = params.get("message") or {}
    parts = message.get("parts") or []
    data_payload: dict[str, Any] = {}
    text_fragments: list[str] = []

    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get("type") == "data" and isinstance(part.get("data"), dict):
            data_payload.update(part["data"])
        elif part.get("type") == "text" and isinstance(part.get("text"), str):
            text = scan_untrusted_text(part["text"].strip(), raise_on_detect=False).sanitized_text
            text_fragments.append(text)
            if text.startswith("{") and not data_payload:
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        data_payload.update(parsed)
                except json.JSONDecodeError as exc:
                    logger.debug("Ignoring non-JSON text part in A2A request: %s", exc)

    borrower = data_payload.get("borrower") or {
        "borrower_id": data_payload.get("borrower_id", f"MSME_{uuid.uuid4().hex[:6].upper()}"),
        "business_name": data_payload.get("business_name", "Dynamic MSME Applicant"),
        "sector": data_payload.get("sector", "Manufacturing"),
        "vintage_years": float(data_payload.get("vintage_years", 4.0)),
        "annual_turnover_ttm_inr": float(data_payload.get("annual_turnover_ttm_inr", 12_000_000)),
        "requested_amount_inr": float(data_payload.get("requested_amount_inr", 1_500_000)),
        "requested_tenure_months": int(data_payload.get("requested_tenure_months", 36)),
    }
    case_id = str(data_payload.get("case_id") or f"A2A_{uuid.uuid4().hex[:8].upper()}")
    borrower_id = str(borrower.get("borrower_id") or f"MSME_{uuid.uuid4().hex[:6].upper()}")
    borrower["borrower_id"] = borrower_id

    context: dict[str, Any] = {
        "borrower": borrower,
        "transactions": data_payload.get("transactions", []),
        "gst_returns": data_payload.get("gst_returns", []),
        "itr_records": data_payload.get("itr_records", []),
        "financial_statements": data_payload.get("financial_statements", []),
        "bureau": data_payload.get("bureau"),
        "kyc": data_payload.get("kyc"),
        "udyam": data_payload.get("udyam"),
        "documents": data_payload.get("documents", []),
        "evidence_gaps": data_payload.get("evidence_gaps", []),
        "policies": data_payload.get("policies", []),
        "sector_benchmark": data_payload.get("sector_benchmark"),
        "prompt_notes": " ".join(text_fragments),
    }
    return case_id, borrower_id, context


class A2AController(Controller):
    path = "/"

    @get(["/.well-known/agent.json", "/.well-known/agent-card.json"])
    async def get_agent_card(self, request: Request) -> dict[str, Any]:
        """Serve the official A2A Agent Card for runtime discovery."""
        settings = get_settings()
        fwd_proto = request.headers.get("x-forwarded-proto")
        fwd_host = request.headers.get("x-forwarded-host")
        if fwd_host:
            req_base = f"{fwd_proto or request.url.scheme}://{fwd_host}"
        elif request.url.netloc:
            req_base = f"{request.url.scheme}://{request.url.netloc}"
        else:
            req_base = settings.a2a_base_url
        return _build_agent_card(req_base).model_dump()

    @get("/utcp")
    async def get_utcp_manual(self, request: Request) -> dict[str, Any]:
        """Serve the UTCP v1.0 discovery manual for 1-hop tool calling."""
        settings = get_settings()
        fwd_proto = request.headers.get("x-forwarded-proto")
        fwd_host = request.headers.get("x-forwarded-host")
        if fwd_host:
            req_base = f"{fwd_proto or request.url.scheme}://{fwd_host}"
        elif request.url.netloc:
            req_base = f"{request.url.scheme}://{request.url.netloc}"
        else:
            req_base = settings.a2a_base_url
        return build_utcp_manual(req_base)

    @get("/a2a/tasks/{task_id:str}")
    async def get_task(self, task_id: str) -> dict[str, Any]:
        """Retrieve an A2A task, its state transition history, and artifacts."""
        task = GLOBAL_A2A_TASK_STORE.get(task_id)
        if not task:
            raise NotFoundError(f"Task '{task_id}' not found.")
        return task.model_dump()

    @post("/a2a")
    async def handle_jsonrpc(self, data: dict[str, Any]) -> dict[str, Any] | Response:
        """Handle A2A JSON-RPC 2.0 requests (tasks/send, tasks/get, tasks/cancel)."""
        try:
            rpc = JsonRpcRequest.model_validate(data)
        except ValidationError as exc:
            return Response(
                content=JsonRpcResponse(
                    id=data.get("id") if isinstance(data, dict) else None,
                    error=JsonRpcError(code=-32600, message=f"Invalid JSON-RPC request: {exc}"),
                ).model_dump(),
                status_code=400,
            )

        if rpc.method in ("tasks/send", "message/send"):
            task_id = str(rpc.params.get("id") or f"TASK_{uuid.uuid4().hex[:10].upper()}")
            session_id = rpc.params.get("sessionId")
            raw_msg = rpc.params.get("message") or {"role": "user", "parts": []}
            try:
                user_msg = A2AProtocolMessage.model_validate(raw_msg)
            except ValidationError:
                user_msg = A2AProtocolMessage(role="user", parts=[TextPart(text=json.dumps(raw_msg, default=str))])

            GLOBAL_A2A_TASK_STORE.create(task_id, session_id=session_id, user_msg=user_msg)
            GLOBAL_A2A_TASK_STORE.transition(
                task_id,
                TaskState.WORKING,
                message=A2AProtocolMessage(
                    role="agent",
                    parts=[TextPart(text="Executing CredNexus 7-agent underwriting pipeline...")],
                ),
            )

            try:
                settings = get_settings()
                case_id, borrower_id, ctx = _extract_case_context(rpc.params)
                orch = MasterUnderwritingOrchestrator()
                bb = await asyncio.wait_for(
                    orch.run_case(
                        case_id=case_id,
                        borrower_id=borrower_id,
                        context=ctx,
                        trigger="a2a_jsonrpc",
                    ),
                    timeout=float(settings.a2a_timeout_seconds),
                )
                artifact = Artifact(
                    name="underwriting-appraisal-artifact",
                    description="Computed MSME financial metrics, risk grade, loan proposal, and CAM summary.",
                    parts=[
                        TextPart(text=str(bb.cam_summary.get("executive_summary") or "Underwriting completed.")),
                        DataPart(
                            data={
                                "case_id": case_id,
                                "borrower_id": borrower_id,
                                "correlation_id": bb.correlation_id,
                                "financial_metrics": bb.financial_metrics,
                                "risk_assessment": bb.risk_assessment,
                                "loan_proposal": bb.loan_proposal,
                                "cam_summary": bb.cam_summary,
                                "a2a_messages_count": len(bb.a2a_messages),
                                "executions": [
                                    {
                                        "agent_name": r.agent_name,
                                        "status": r.status.value,
                                        "model": f"{r.model_provider}/{r.model_name}",
                                    }
                                    for r in bb.execution_history
                                ],
                            }
                        ),
                    ],
                    metadata={"protocol": "A2A/0.2.5", "case_id": case_id},
                )
                task = GLOBAL_A2A_TASK_STORE.transition(
                    task_id,
                    TaskState.COMPLETED,
                    message=A2AProtocolMessage(
                        role="agent",
                        parts=[TextPart(text=f"Completed underwriting for {case_id} ({bb.cam_summary.get('cam_id')}).")],
                    ),
                    artifacts=[artifact],
                )
                return JsonRpcResponse(id=rpc.id, result=task.model_dump()).model_dump()
            except Exception as exc:
                task = GLOBAL_A2A_TASK_STORE.transition(
                    task_id,
                    TaskState.FAILED,
                    message=A2AProtocolMessage(role="agent", parts=[TextPart(text=f"Task failed: {exc}")]),
                )
                return JsonRpcResponse(id=rpc.id, result=task.model_dump()).model_dump()

        if rpc.method == "tasks/get":
            task_id = str(rpc.params.get("id") or "")
            task = GLOBAL_A2A_TASK_STORE.get(task_id)
            if not task:
                return JsonRpcResponse(
                    id=rpc.id,
                    error=JsonRpcError(code=-32001, message=f"Task '{task_id}' not found."),
                ).model_dump()
            return JsonRpcResponse(id=rpc.id, result=task.model_dump()).model_dump()

        if rpc.method == "tasks/cancel":
            task_id = str(rpc.params.get("id") or "")
            task = GLOBAL_A2A_TASK_STORE.get(task_id)
            if not task:
                return JsonRpcResponse(
                    id=rpc.id,
                    error=JsonRpcError(code=-32001, message=f"Task '{task_id}' not found."),
                ).model_dump()
            if task.status.state not in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELED):
                task = GLOBAL_A2A_TASK_STORE.transition(task_id, TaskState.CANCELED)
            return JsonRpcResponse(id=rpc.id, result=task.model_dump()).model_dump()

        return JsonRpcResponse(
            id=rpc.id,
            error=JsonRpcError(code=-32601, message=f"Method '{rpc.method}' not found."),
        ).model_dump()
