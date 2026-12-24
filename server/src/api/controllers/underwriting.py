"""Underwriting Desk, Multi-Agent Execution, Delta Recalculation, CAM, Ledger & Approval Routes."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from litestar import Controller, Request, get, post
from litestar.response import File
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.cashflow_analysis import compute_verified_case_financials
from agents.doc_verify.schemas import (
    ApplicationContext,
    BorrowerProfile,
    DocumentRecord,
    ExtractedFieldRecord,
    VerificationResult,
)
from agents.doc_verify.steps.finalization import log_verification_audit
from config import get_platform_settings, get_settings
from infrastructure.database.doc_verify_store import SupabaseDocVerifyStore
from infrastructure.database.models import (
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
from infrastructure.database.supabase import build_supabase_client
from infrastructure.exceptions import AuthorizationError, NotFoundError
from infrastructure.security.rbac import UserRole, require_roles
from infrastructure.vector_store.case_memory import find_similar_historical_cases
from modules.approval_audit.application.services.audit_service import append_audit_event
from modules.cam_generation.application.services.cam_builder import render_cam_pdf
from modules.document_intelligence.application.services.constitution_checklist import (
    evaluate_hdfc_msme_checklist,
)
from modules.document_intelligence.application.services.pdf_extractor import (
    extract_document_content,
)
from modules.evidence_graph.application.services.graph_builder import build_evidence_graph
from modules.financial_engine.application.services.calculator import (
    simulate_financial_scenario,
)
from modules.fraud_investigation.application.services.fraud_detector import investigate_transactions
from modules.mock_ledger.application.services.ledger_service import (
    post_sanction_to_mock_ledger,
)
from orchestration.orchestrator import (
    MasterUnderwritingOrchestrator,
    PipelineLogCollector,
    build_pipeline_test_report,
)

logger = logging.getLogger("crednexus.api.underwriting")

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


def _summarize_documents(documents: list[dict]) -> dict:
    counts: dict[str, int] = {}
    confs: list[float] = []
    for d in documents:
        status = str(d.get("processing_status") or "PENDING")
        counts[status] = counts.get(status, 0) + 1
        conf = d.get("ocr_confidence")
        if conf is not None:
            try:
                confs.append(float(conf))
            except (TypeError, ValueError):
                pass
    avg_conf = round((sum(confs) / len(confs)) * 100, 1) if confs else 0.0
    return {
        "total_documents": len(documents),
        "status_counts": counts,
        "avg_ocr_confidence_pct": avg_conf,
    }


async def _build_doc_verify_context(app: LoanApplicationORM, ctx: dict) -> ApplicationContext:
    """Build a read-only `ApplicationContext` for Agent 1 (`doc_verify_agent`) from DB + OCR."""
    b = ctx.get("borrower") or {}
    kyc = ctx.get("kyc") or {}
    udyam = ctx.get("udyam") or {}
    app_details = getattr(app, "application_details", None) or {}
    sec_02 = app_details.get("section_02") if isinstance(app_details, dict) else {}
    sec_02 = sec_02 if isinstance(sec_02, dict) else {}

    borrower_profile = BorrowerProfile(
        borrower_id=str(app.borrower_id),
        business_name=str(b.get("business_name") or ""),
        legal_name=b.get("business_name"),
        constitution=str(b.get("constitution") or "Proprietorship"),
        owner_name=b.get("owner_name"),
        pan_number=kyc.get("pan_synthetic"),
        pan_masked=kyc.get("pan_masked"),
        gstin_masked=sec_02.get("gstin") if isinstance(sec_02.get("gstin"), str) else None,
        udyam_number=udyam.get("udyam_number"),
        aadhaar_masked=kyc.get("aadhaar_masked"),
        sector=b.get("sector"),
        state=b.get("state"),
        district=b.get("district"),
        pin_code=b.get("pin_code"),
        business_address=b.get("business_address"),
        contact_email=b.get("contact_email"),
        contact_phone=b.get("contact_phone"),
        annual_turnover_ttm_inr=b.get("annual_turnover_ttm_inr"),
        requested_amount_inr=float(app.requested_amount_inr) if app.requested_amount_inr is not None else None,
        requested_tenure_months=app.requested_tenure_months,
        application_date=str(app.application_date) if app.application_date else None,
        loan_product=app.product_code,
        kyc_overall_status=kyc.get("kyc_overall_status"),
    )

    doc_records: list[DocumentRecord] = []
    for d in ctx.get("documents") or []:
        doc_id = str(d.get("document_id") or "")
        doc_type = str(d.get("doc_type") or "UNKNOWN")
        storage_uri = d.get("storage_uri")
        detected_doc_type = d.get("detected_doc_type")
        page_count: int | None = None
        ocr_engine = d.get("ocr_engine")
        model_version = d.get("model_version")
        ocr_conf = float(d["ocr_confidence"]) if d.get("ocr_confidence") is not None else None
        extracted_payload: dict = {}
        extracted_fields: list[ExtractedFieldRecord] = []
        raw_text_preview: str | None = None

        if storage_uri and Path(str(storage_uri)).exists():
            try:
                extraction = await asyncio.to_thread(
                    extract_document_content,
                    file_path=str(storage_uri),
                    doc_type=doc_type,
                    document_id=doc_id,
                    file_checksum=d.get("sha256"),
                )
                detected_doc_type = extraction.get("detected_doc_type") or detected_doc_type
                page_count = extraction.get("page_count")
                ocr_engine = extraction.get("ocr_engine") or ocr_engine
                model_version = extraction.get("model_version") or model_version
                if extraction.get("ocr_confidence") is not None:
                    ocr_conf = float(extraction["ocr_confidence"])
                extracted_payload = dict(extraction.get("structured_data") or {})
                raw_text_preview = extraction.get("safe_preview") or None
                for ev in extraction.get("field_evidence") or []:
                    fname = str(ev.get("field_name") or "")
                    if not fname:
                        continue
                    norm_val = ev.get("normalized_value")
                    num_val = float(norm_val) if isinstance(norm_val, (int, float)) and not isinstance(norm_val, bool) else None
                    extracted_fields.append(
                        ExtractedFieldRecord(
                            field_name=fname,
                            field_value=str(ev.get("original_text")) if ev.get("original_text") is not None else None,
                            numeric_value=num_val,
                            normalized_value=norm_val,
                            source_page=int(ev["page_number"]) if ev.get("page_number") else None,
                            confidence=float(ev["field_confidence"]) if ev.get("field_confidence") is not None else None,
                            missing_reason=ev.get("missing_reason"),
                        )
                    )
            except Exception as exc:
                logger.warning(
                    "[underwriting] ocr_enrich doc_id=%s skipped error=%s",
                    doc_id,
                    str(exc)[:200],
                )

        doc_records.append(
            DocumentRecord(
                document_id=doc_id,
                application_id=str(app.case_id),
                borrower_id=str(app.borrower_id),
                doc_type=doc_type,
                detected_doc_type=detected_doc_type,
                file_name=str(d.get("file_name") or ""),
                mime_type=d.get("mime_type"),
                file_size_bytes=d.get("file_size_bytes"),
                storage_uri=str(storage_uri) if storage_uri else None,
                current_version=int(d.get("current_version") or 1),
                page_count=page_count,
                observed_pages=(
                    list(range(1, page_count + 1))
                    if page_count and page_count > 0
                    else sorted({f.source_page for f in extracted_fields if f.source_page})
                ),
                processing_status=str(d.get("processing_status") or "EXTRACTED"),
                ocr_confidence=ocr_conf,
                ocr_engine=ocr_engine,
                model_version=model_version,
                sha256=d.get("sha256"),
                is_duplicate=bool(d.get("is_duplicate", False)),
                extracted_payload=extracted_payload,
                extracted_fields=extracted_fields,
                raw_text_preview=raw_text_preview,
                uploaded_at=d.get("uploaded_at"),
            )
        )

    return ApplicationContext(
        application_id=str(app.case_id),
        borrower=borrower_profile,
        documents=doc_records,
        existing_gst_returns=ctx.get("gst_returns") or [],
        existing_itr_records=ctx.get("itr_records") or [],
        existing_financial_statements=ctx.get("financial_statements") or [],
        metadata={"application_status": app.status, "current_stage": app.current_stage},
    )


async def _persist_doc_verify_to_supabase(raw_result: dict | None) -> dict:
    """Best-effort persistence of Agent 1 VerificationResult to Supabase verification tables."""
    app_settings = get_settings()
    platform_settings = get_platform_settings()
    if app_settings.database_url.startswith("sqlite"):
        return {"status": "SKIPPED", "detail": "Local SQLite mode (Supabase sync bypassed)"}
    if not platform_settings.supabase_configured:
        return {"status": "SKIPPED", "detail": "Supabase credentials not configured"}
    if not raw_result:
        return {"status": "SKIPPED", "detail": "No doc_verify result produced"}

    try:
        parsed = VerificationResult.model_validate(raw_result)
        store = SupabaseDocVerifyStore(build_supabase_client(platform_settings))
        await store.save_verification_result(parsed)
        await log_verification_audit(
            store,
            application_id=parsed.application_id,
            borrower_id=parsed.borrower_id,
            verification_id=parsed.verification_id,
            action="VERIFICATION_COMPLETED",
            actor_id="underwriting_pipeline",
            details={
                "decision": parsed.decision.value,
                "financial_analysis_ready": parsed.financial_analysis_ready,
                "issue_counts": parsed.issue_counts,
                "llm_fallback_used": parsed.llm_fallback_used,
                "duration_ms": parsed.duration_ms,
            },
        )
        logger.info(
            "[underwriting] supabase_sync verification_id=%s status=ok",
            parsed.verification_id,
        )
        return {
            "status": "PASS",
            "detail": f"Persisted {parsed.verification_id} to Supabase",
        }
    except Exception as exc:
        logger.warning("[underwriting] supabase_sync status=warning error=%s", str(exc)[:250])
        return {"status": "WARN", "detail": f"Supabase sync warning: {str(exc)[:180]}"}


class UnderwritingController(Controller):
    path = "/api/v1/underwriting"

    @get("/cases/{case_id:str}")
    async def get_case_workspace(self, request: Request, case_id: str, db_session: AsyncSession) -> dict:
        user = get_current_user(request)
        app, ctx = await _load_case_context(db_session, case_id)
        if user.role_name == UserRole.BORROWER and ctx["borrower"].get("user_id") != user.user_id:
            raise AuthorizationError("Borrowers can only inspect their own cases.")

        verified = compute_verified_case_financials(ctx, case_id=case_id, borrower_id=app.borrower_id)
        metrics = verified["metrics"]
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
            "cashflow_summary": {
                **verified["spec_outputs"],
                "transaction_categorization": verified["cat_summary"].model_dump(),
                "monthly_cashflow": [m.model_dump() for m in verified["tx_analysis"]["monthly_cashflow"]],
            },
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

        t_pipeline_start = time.perf_counter()
        app, ctx = await _load_case_context(db_session, case_id)
        loop_no = app.rework_loop_count + (1 if data.changed_modules else 0)
        orchestrator = MasterUnderwritingOrchestrator()

        with PipelineLogCollector() as log_collector:
            doc_verify_ctx = await _build_doc_verify_context(app, ctx)
            ctx["doc_verify_context"] = doc_verify_ctx
            logger.info(
                "[underwriting] doc_verify_context ready case_id=%s docs=%d",
                case_id,
                len(doc_verify_ctx.documents),
            )

            bb = await orchestrator.run_case(
                case_id=case_id,
                borrower_id=app.borrower_id,
                context=ctx,
                changed_modules=data.changed_modules,
                loop_no=loop_no,
                trigger=data.trigger,
                enforce_doc_verify_gate=data.enforce_doc_verify_gate,
                parallel_agents=data.parallel_agents,
            )

            supabase_status = await _persist_doc_verify_to_supabase(
                bb.extracted_fields.get("doc_verify_result")
            )

        total_latency_ms = int((time.perf_counter() - t_pipeline_start) * 1000)
        test_report = build_pipeline_test_report(
            blackboard=bb,
            documents_summary=_summarize_documents(ctx.get("documents") or []),
            supabase_storage_status=supabase_status,
            logs=log_collector.entries,
            total_latency_ms=total_latency_ms,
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
                        finding_id=f"{run.execution_id}_{f.finding_id}"[:64],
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
            "test_report": test_report,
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
        verified = compute_verified_case_financials(ctx, case_id=case_id)
        spec_outputs = verified["spec_outputs"]
        monthly_surplus = spec_outputs["cash_available_for_debt_service"]
        existing_emi = spec_outputs["effective_monthly_debt_service"]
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
