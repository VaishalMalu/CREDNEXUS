"""Underwriting Desk, Multi-Agent Execution, Delta Recalculation, CAM, Ledger & Approval Routes."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from litestar import Controller, Request, get, post
from litestar.response import File
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.agents.orchestrator.master_orchestrator import MasterUnderwritingOrchestrator
from crednexus.infrastructure.database.models import (
    AgentExecutionLogORM,
    AgentFindingORM,
    ApprovalRecordORM,
    AuditTrailORM,
    BankTransactionORM,
    BorrowerORM,
    BureauRecordORM,
    CreditAppraisalMemoORM,
    DocumentORM,
    EvidenceGapORM,
    FinancialStatementORM,
    GstReturnORM,
    ItrRecordORM,
    KycRecordORM,
    LendingPolicyORM,
    LoanApplicationORM,
    LoanProposalORM,
    MockLedgerORM,
    PolicyEvaluationORM,
    SectorBenchmarkORM,
    UdyamRecordORM,
)
from crednexus.infrastructure.vector_store.case_memory import find_similar_historical_cases
from crednexus.modules.approval_audit.application.services.audit_service import append_audit_event
from crednexus.modules.cam_generation.application.services.cam_builder import render_cam_pdf
from crednexus.modules.document_intelligence.application.services.constitution_checklist import (
    evaluate_hdfc_msme_checklist,
)
from crednexus.modules.evidence_graph.application.services.graph_builder import build_evidence_graph
from crednexus.modules.financial_engine.application.services.calculator import (
    compute_case_financial_metrics,
    simulate_financial_scenario,
)
from crednexus.modules.fraud_investigation.application.services.fraud_detector import investigate_transactions
from crednexus.modules.mock_ledger.application.services.ledger_service import (
    post_sanction_to_mock_ledger,
)
from crednexus.shared.exceptions import AuthorizationError, NotFoundError
from crednexus.shared.security.rbac import UserRole, require_roles

from ..middlewares.auth import get_current_user
from ..schemas.underwriting import (
    EvidenceGapRequest,
    OfficerDecisionRequest,
    RunUnderwritingRequest,
    ScenarioSimRequest,
)


def _orm_to_dict(obj: object) -> dict:
    out: dict = {}
    for col in obj.__table__.columns:  # type: ignore[attr-defined]
        val = getattr(obj, col.name)
        if isinstance(val, Decimal):
            val = float(val)
        elif isinstance(val, (datetime, date)):
            val = val.isoformat()
        out[col.name] = val
    return out


async def _load_case_context(db_session: AsyncSession, case_id: str) -> tuple[LoanApplicationORM, dict]:
    app = (
        await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
    ).scalar_one_or_none()
    if not app:
        raise NotFoundError(f"Case '{case_id}' not found.")

    borrower = (
        await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == app.borrower_id))
    ).scalar_one()
    kyc = (
        await db_session.execute(select(KycRecordORM).where(KycRecordORM.borrower_id == app.borrower_id))
    ).scalar_one_or_none()
    bureau = (
        await db_session.execute(select(BureauRecordORM).where(BureauRecordORM.borrower_id == app.borrower_id))
    ).scalar_one_or_none()
    udyam = (
        await db_session.execute(select(UdyamRecordORM).where(UdyamRecordORM.borrower_id == app.borrower_id))
    ).scalar_one_or_none()
    txns = (
        await db_session.execute(
            select(BankTransactionORM)
            .where(BankTransactionORM.borrower_id == app.borrower_id)
            .order_by(BankTransactionORM.txn_date)
        )
    ).scalars().all()
    gst = (
        await db_session.execute(select(GstReturnORM).where(GstReturnORM.borrower_id == app.borrower_id))
    ).scalars().all()
    itr = (
        await db_session.execute(select(ItrRecordORM).where(ItrRecordORM.borrower_id == app.borrower_id))
    ).scalars().all()
    fs = (
        await db_session.execute(select(FinancialStatementORM).where(FinancialStatementORM.borrower_id == app.borrower_id))
    ).scalars().all()
    docs = (
        await db_session.execute(select(DocumentORM).where(DocumentORM.case_id == case_id))
    ).scalars().all()
    gaps = (
        await db_session.execute(select(EvidenceGapORM).where(EvidenceGapORM.case_id == case_id))
    ).scalars().all()
    policies = (
        await db_session.execute(select(LendingPolicyORM).where(LendingPolicyORM.is_active.is_(True)))
    ).scalars().all()
    bench = None
    if borrower.sector:
        bench = (
            await db_session.execute(select(SectorBenchmarkORM).where(SectorBenchmarkORM.sector == borrower.sector))
        ).scalar_one_or_none()

    ctx = {
        "borrower": _orm_to_dict(borrower),
        "kyc": _orm_to_dict(kyc) if kyc else None,
        "bureau": _orm_to_dict(bureau) if bureau else None,
        "udyam": _orm_to_dict(udyam) if udyam else None,
        "transactions": [_orm_to_dict(t) for t in txns],
        "gst_returns": [_orm_to_dict(g) for g in gst],
        "itr_records": [_orm_to_dict(i) for i in itr],
        "financial_statements": [_orm_to_dict(f) for f in fs],
        "documents": [_orm_to_dict(d) for d in docs],
        "evidence_gaps": [_orm_to_dict(g) for g in gaps],
        "policies": [_orm_to_dict(p) for p in policies],
        "sector_benchmark": _orm_to_dict(bench) if bench else None,
    }
    return app, ctx


class UnderwritingController(Controller):
    path = "/api/v1/underwriting"

    @get("/cases/{case_id:str}")
    async def get_case_workspace(self, request: Request, case_id: str, db_session: AsyncSession) -> dict:
        user = get_current_user(request)
        app, ctx = await _load_case_context(db_session, case_id)
        if user.role_name == UserRole.BORROWER and ctx["borrower"].get("user_id") != user.user_id:
            raise AuthorizationError("Borrowers can only inspect their own cases.")

        metrics = compute_case_financial_metrics(
            borrower=ctx["borrower"],
            transactions=ctx["transactions"],
            gst_returns=ctx["gst_returns"],
            itr_records=ctx["itr_records"],
            financial_statements=ctx["financial_statements"],
            bureau_record=ctx["bureau"],
        )
        findings = (
            await db_session.execute(select(AgentFindingORM).where(AgentFindingORM.case_id == case_id))
        ).scalars().all()
        pol_evals = (
            await db_session.execute(select(PolicyEvaluationORM).where(PolicyEvaluationORM.case_id == case_id))
        ).scalars().all()
        proposal = (
            await db_session.execute(
                select(LoanProposalORM)
                .where(LoanProposalORM.case_id == case_id)
                .order_by(desc(LoanProposalORM.version))
                .limit(1)
            )
        ).scalar_one_or_none()
        cam = (
            await db_session.execute(
                select(CreditAppraisalMemoORM)
                .where(CreditAppraisalMemoORM.case_id == case_id)
                .order_by(desc(CreditAppraisalMemoORM.version))
                .limit(1)
            )
        ).scalar_one_or_none()
        runs = (
            await db_session.execute(
                select(AgentExecutionLogORM)
                .where(AgentExecutionLogORM.case_id == case_id)
                .order_by(desc(AgentExecutionLogORM.started_at))
                .limit(30)
            )
        ).scalars().all()
        approvals = (
            await db_session.execute(
                select(ApprovalRecordORM).where(ApprovalRecordORM.case_id == case_id)
            )
        ).scalars().all()
        ledger = (
            await db_session.execute(select(MockLedgerORM).where(MockLedgerORM.case_id == case_id))
        ).scalars().all()
        audit = (
            await db_session.execute(
                select(AuditTrailORM).where(AuditTrailORM.case_id == case_id).order_by(desc(AuditTrailORM.event_ts)).limit(50)
            )
        ).scalars().all()

        similar_cases = await find_similar_historical_cases(
            db_session,
            exclude_borrower_id=app.borrower_id,
            sector=ctx["borrower"].get("sector"),
            requested_amount_inr=float(app.requested_amount_inr),
        )

        graph = build_evidence_graph(
            case_id=case_id,
            borrower=ctx["borrower"],
            documents=ctx["documents"],
            metrics=metrics,
            findings=[_orm_to_dict(f) for f in findings],
            policy_evaluations=[_orm_to_dict(p) for p in pol_evals],
            proposal=_orm_to_dict(proposal) if proposal else None,
            approval=_orm_to_dict(approvals[0]) if approvals else None,
        )

        constitution_checklist = evaluate_hdfc_msme_checklist(
            borrower=ctx["borrower"],
            documents=ctx["documents"],
            kyc=ctx["kyc"],
            udyam=ctx["udyam"],
            itr_records=ctx["itr_records"],
            financial_statements=ctx["financial_statements"],
            transactions=ctx["transactions"],
        )
        fraud_preview = investigate_transactions(
            case_id=case_id,
            transactions=ctx["transactions"],
            metrics=metrics,
        )
        borrower_queries = list(fraud_preview.get("borrower_queries") or [])
        for missing_item in constitution_checklist.get("items", []):
            if missing_item.get("status") == "MISSING":
                borrower_queries.append(
                    {
                        "query_id": f"DOC_{missing_item['doc_code']}",
                        "category": "MISSING_MANDATORY_DOC",
                        "related_txn_id": None,
                        "prompt": f"Please upload {missing_item['label']} ({missing_item['category']}).",
                    }
                )

        return {
            "application": _orm_to_dict(app),
            "borrower": ctx["borrower"],
            "kyc": ctx["kyc"],
            "bureau": ctx["bureau"],
            "udyam": ctx["udyam"],
            "documents": ctx["documents"],
            "constitution_checklist": constitution_checklist,
            "borrower_queries": borrower_queries,
            "evidence_gaps": ctx["evidence_gaps"],
            "financial_metrics": metrics,
            "sector_benchmark": ctx["sector_benchmark"],
            "findings": [_orm_to_dict(f) for f in findings],
            "policy_evaluations": [_orm_to_dict(p) for p in pol_evals],
            "proposal": _orm_to_dict(proposal) if proposal else None,
            "cam": _orm_to_dict(cam) if cam else None,
            "agent_runs": [_orm_to_dict(r) for r in runs],
            "approvals": [_orm_to_dict(a) for a in approvals],
            "ledger_entries": [_orm_to_dict(entry) for entry in ledger],
            "audit_trail": [_orm_to_dict(a) for a in audit],
            "evidence_graph": graph,
            "similar_historical_cases": [s.__dict__ for s in similar_cases],
            "sample_transactions": ctx["transactions"][:50],
        }

    @post("/cases/{case_id:str}/run")
    async def run_underwriting_agents(
        self,
        request: Request,
        case_id: str,
        data: RunUnderwritingRequest,
        db_session: AsyncSession,
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.CREDIT_OFFICER, UserRole.ADMIN)

        app, ctx = await _load_case_context(db_session, case_id)
        loop_no = app.rework_loop_count + (1 if data.changed_modules else 0)
        orchestrator = MasterUnderwritingOrchestrator()

        bb = await orchestrator.run_case(
            case_id=case_id,
            borrower_id=app.borrower_id,
            context=ctx,
            changed_modules=data.changed_modules,
            loop_no=loop_no,
            trigger=data.trigger,
        )

        # Persist agent execution logs
        for run in bb.execution_history:
            db_session.add(
                AgentExecutionLogORM(
                    run_id=run.execution_id,
                    case_id=case_id,
                    borrower_id=app.borrower_id,
                    correlation_id=bb.correlation_id,
                    loop_no=loop_no,
                    trigger=data.trigger,
                    agent=run.agent_name,
                    started_at=run.started_at,
                    ended_at=run.ended_at,
                    duration_ms=run.duration_ms,
                    status=run.status.value,
                    model=f"{run.model_provider}/{run.model_name}",
                    fallback_level=run.fallback_level,
                    tokens_in=run.tokens_in,
                    tokens_out=run.tokens_out,
                    input_hash=run.input_hash,
                    output_hash=run.output_hash,
                )
            )
            for f in run.findings:
                db_session.add(
                    AgentFindingORM(
                        finding_id=f.finding_id,
                        case_id=case_id,
                        borrower_id=app.borrower_id,
                        run_id=run.execution_id,
                        agent_name=f.agent_name,
                        finding_category=f.category,
                        severity=f.severity.value,
                        confidence=Decimal(str(f.confidence)) if f.confidence is not None else None,
                        title=f.title,
                        explanation=f.explanation,
                        related_transaction_ids=f.related_transaction_ids,
                        source_document_refs=f.source_document_refs,
                        recommended_action=f.recommended_action,
                    )
                )

        if bb.policy_evaluations:
            for pe in bb.policy_evaluations:
                db_session.add(
                    PolicyEvaluationORM(
                        evaluation_id=pe["evaluation_id"],
                        case_id=case_id,
                        borrower_id=app.borrower_id,
                        policy_id=pe["policy_id"],
                        parameter=pe["parameter"],
                        observed_value=pe["observed_value"],
                        operator=pe["operator"],
                        threshold=pe["threshold"],
                        result=pe["result"],
                        severity=pe["severity"],
                        action_on_breach=pe["action_on_breach"],
                    )
                )

        if bb.loan_proposal:
            db_session.add(
                LoanProposalORM(
                    proposal_id=bb.loan_proposal["proposal_id"],
                    case_id=case_id,
                    borrower_id=app.borrower_id,
                    version=loop_no + 1,
                    recommended_amount_inr=Decimal(str(bb.loan_proposal["recommended_amount_inr"])),
                    recommended_tenure_months=int(bb.loan_proposal["recommended_tenure_months"]),
                    illustrative_rate_pct=Decimal(str(bb.loan_proposal["illustrative_rate_pct"])),
                    estimated_emi_inr=Decimal(str(bb.loan_proposal["estimated_emi_inr"])),
                    collateral_required=bool(bb.loan_proposal["collateral_required"]),
                    collateral_notes=bb.loan_proposal["collateral_notes"],
                    risk_mitigations=bb.loan_proposal["risk_mitigations"],
                    assumptions=bb.loan_proposal["assumptions"],
                )
            )

        if bb.cam_summary:
            pdf_uri = render_cam_pdf(bb.cam_summary)
            db_session.add(
                CreditAppraisalMemoORM(
                    cam_id=bb.cam_summary["cam_id"],
                    case_id=case_id,
                    borrower_id=app.borrower_id,
                    version=loop_no + 1,
                    executive_summary=bb.cam_summary["executive_summary"],
                    cam_payload=bb.cam_summary,
                    pdf_storage_uri=pdf_uri,
                    generated_by="cam_agent",
                )
            )

        app.rework_loop_count = loop_no
        app.status = "READY_FOR_REVIEW"
        app.current_stage = "OFFICER_REVIEW"

        await append_audit_event(
            db_session,
            case_id=case_id,
            borrower_id=app.borrower_id,
            actor_type="OFFICER",
            actor_id=user.user_id,
            action="DELTA_RECALCULATION_COMPLETED" if data.changed_modules else "UNDERWRITING_PIPELINE_COMPLETED",
            entity_ref=bb.correlation_id,
            payload={"loop_no": loop_no, "changed_modules": data.changed_modules},
        )

        return {
            "case_id": case_id,
            "correlation_id": bb.correlation_id,
            "loop_no": loop_no,
            "executions": [r.model_dump() for r in bb.execution_history],
            "a2a_messages": [m.model_dump() for m in bb.a2a_messages],
            "cam_id": bb.cam_summary.get("cam_id") if bb.cam_summary else None,
        }

    @post("/cases/{case_id:str}/evidence-gaps")
    async def request_evidence_gap(
        self,
        request: Request,
        case_id: str,
        data: EvidenceGapRequest,
        db_session: AsyncSession,
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.CREDIT_OFFICER, UserRole.ADMIN)
        app = (
            await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
        ).scalar_one_or_none()
        if not app:
            raise NotFoundError(f"Case '{case_id}' not found.")

        gap_id = f"GAP_{uuid.uuid4().hex[:8].upper()}"
        gap = EvidenceGapORM(
            gap_id=gap_id,
            case_id=case_id,
            borrower_id=app.borrower_id,
            gap_type=data.gap_type,
            severity=data.severity,
            description=data.description,
            required_evidence=data.required_evidence,
            affected_module=data.affected_module,
            status="REQUESTED",
            rework_loop=app.rework_loop_count + 1,
        )
        db_session.add(gap)
        app.status = "EVIDENCE_REQUESTED"
        await append_audit_event(
            db_session,
            case_id=case_id,
            borrower_id=app.borrower_id,
            actor_type="OFFICER",
            actor_id=user.user_id,
            action="EVIDENCE_REQUESTED",
            entity_ref=gap_id,
            payload={"affected_module": data.affected_module, "gap_type": data.gap_type},
        )
        return {"gap_id": gap_id, "status": "REQUESTED", "affected_module": data.affected_module}

    @post("/cases/{case_id:str}/simulate")
    async def simulate_scenario(
        self,
        request: Request,
        case_id: str,
        data: ScenarioSimRequest,
        db_session: AsyncSession,
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.CREDIT_OFFICER, UserRole.ADMIN)
        _, ctx = await _load_case_context(db_session, case_id)
        metrics = compute_case_financial_metrics(
            borrower=ctx["borrower"],
            transactions=ctx["transactions"],
            gst_returns=ctx["gst_returns"],
            itr_records=ctx["itr_records"],
            financial_statements=ctx["financial_statements"],
            bureau_record=ctx["bureau"],
        )
        monthly_surplus = float(metrics.get("mean_monthly_credit_inr") or 0) * 0.14
        existing_emi = float(metrics.get("monthly_existing_emi_inr") or 0)
        return simulate_financial_scenario(
            requested_amount_inr=data.requested_amount_inr,
            tenure_months=data.tenure_months,
            annual_rate_pct=data.annual_rate_pct,
            monthly_surplus_inr=monthly_surplus,
            existing_monthly_emi_inr=existing_emi,
            cashflow_stress_pct=data.cashflow_stress_pct,
        )

    @post("/cases/{case_id:str}/decision")
    async def submit_officer_decision(
        self,
        request: Request,
        case_id: str,
        data: OfficerDecisionRequest,
        db_session: AsyncSession,
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.CREDIT_OFFICER)

        app = (
            await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
        ).scalar_one_or_none()
        if not app:
            raise NotFoundError(f"Case '{case_id}' not found.")

        approval_id = f"APR_{uuid.uuid4().hex[:10].upper()}"
        approved_amt = data.approved_amount_inr or float(app.requested_amount_inr)
        record = ApprovalRecordORM(
            approval_id=approval_id,
            case_id=case_id,
            borrower_id=app.borrower_id,
            officer_id=user.user_id,
            decision=data.decision,
            approved_amount_inr=Decimal(str(approved_amt)) if data.decision == "APPROVE" else None,
            approved_tenure_months=data.approved_tenure_months or app.requested_tenure_months or 36,
            approved_rate_pct=Decimal(str(data.approved_rate_pct or 10.75)),
            decision_reason=data.decision_reason,
        )
        db_session.add(record)
        await db_session.flush()

        ledger_id = None
        if data.decision == "APPROVE":
            app.status = "APPROVED"
            ledger_entry = await post_sanction_to_mock_ledger(
                db_session,
                case_id=case_id,
                borrower_id=app.borrower_id,
                approval_id=approval_id,
                amount_inr=approved_amt,
                idempotency_key=f"SANCTION_{case_id}_{approval_id}",
            )
            ledger_id = ledger_entry.ledger_id
        elif data.decision == "REJECT":
            app.status = "REJECTED"
        else:
            app.status = "RETURNED"

        await append_audit_event(
            db_session,
            case_id=case_id,
            borrower_id=app.borrower_id,
            actor_type="CREDIT_OFFICER",
            actor_id=user.user_id,
            action=f"OFFICER_DECISION_{data.decision}",
            entity_ref=approval_id,
            payload={"decision": data.decision, "ledger_id": ledger_id},
        )
        return {"approval_id": approval_id, "decision": data.decision, "status": app.status, "ledger_id": ledger_id}

    @get("/cases/{case_id:str}/cam/pdf")
    async def download_cam_pdf(self, request: Request, case_id: str, db_session: AsyncSession) -> File:
        get_current_user(request)
        cam = (
            await db_session.execute(
                select(CreditAppraisalMemoORM)
                .where(CreditAppraisalMemoORM.case_id == case_id)
                .order_by(desc(CreditAppraisalMemoORM.version))
                .limit(1)
            )
        ).scalar_one_or_none()
        if not cam or not cam.pdf_storage_uri or not Path(cam.pdf_storage_uri).exists():
            raise NotFoundError("CAM PDF not yet generated for this case. Run underwriting first.")
        return File(path=cam.pdf_storage_uri, filename=f"CredNexus_CAM_{case_id}.pdf", media_type="application/pdf")
