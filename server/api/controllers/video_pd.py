"""Litestar controller & UTCP endpoints for Autonomous Video/Voice PD (DB-backed)."""

from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4

from litestar import Controller, get, post
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    AgentFinding,
    FinancialMetric,
    LoanApplication,
    Notification,
    VideoSession,
)
from crednexus.modules.video_pd.engine import (
    evaluate_collateral_vision,
    evaluate_geofence,
    triage_pd_decision,
    verify_spoken_facts,
)
from crednexus.modules.video_pd.schemas import (
    BiometricAndGeoTelemetry,
    GeoPoint,
    PDSessionConfig,
    TranscriptTurn,
    VideoPDReport,
    VisionCheckpointFrame,
)


class StartPDSessionRequest(BaseModel):
    case_id: str
    pd_type: Literal["MSME_BUSINESS_PD", "LAND_PROPERTY_COLLATERAL_PD", "HYBRID_BOTH"] = "MSME_BUSINESS_PD"
    preferred_language: Literal["ta-IN", "hi-IN", "en-IN"] = "en-IN"
    registered_business_geo: GeoPoint
    collateral_geo: GeoPoint | None = None


class CompletePDSessionRequest(BaseModel):
    session_id: str
    case_id: str
    biometrics: BiometricAndGeoTelemetry
    snapshots: list[VisionCheckpointFrame] = Field(default_factory=list)
    transcript: list[TranscriptTurn] = Field(default_factory=list)
    spoken_monthly_sales: float | None = None
    spoken_monthly_emi: float | None = None


class GeofenceCheckRequest(BaseModel):
    captured_lat: float
    captured_lng: float
    target_lat: float
    target_lng: float
    zone_type: Literal["URBAN", "INDUSTRIAL_RURAL"] = "URBAN"


class SpokenFactsRequest(BaseModel):
    spoken_monthly_sales: float | None = None
    ground_truth_monthly_sales: float | None = None
    spoken_monthly_emi: float | None = None
    ground_truth_monthly_emi: float | None = None
    transcript_timestamp_sec: int = 0


class VisionEvalRequest(BaseModel):
    snapshots: list[VisionCheckpointFrame]


class ScheduleLiveCallRequest(BaseModel):
    case_id: str
    officer_name: str
    mode: Literal["INSTANT", "SCHEDULED"] = "SCHEDULED"
    scheduled_slot: str | None = None
    duration_minutes: int = 15
    agenda_items: list[str] = Field(default_factory=list)
    custom_questions: str = ""


class RespondLiveCallRequest(BaseModel):
    action: Literal["ACCEPT", "PROPOSE_ALTERNATE"]
    alternate_slot: str | None = None


class CompleteLiveCallRequest(BaseModel):
    verified_agenda_items: list[str] = Field(default_factory=list)
    officer_notes: str = ""
    verification_satisfied: bool = True


class VideoPDController(Controller):
    path = "/api/v1"

    @post("/pd/sessions/start")
    async def start_pd_session(
        self, data: StartPDSessionRequest, db_session: AsyncSession
    ) -> dict[str, Any]:
        # Pull open anomaly findings dynamically from PostgreSQL
        findings_res = await db_session.execute(
            select(AgentFinding).where(
                AgentFinding.case_id == data.case_id,
                AgentFinding.severity.in_(["HIGH", "CRITICAL"]),
            )
        )
        dynamic_questions = [f.summary for f in findings_res.scalars().all() if f.summary]

        session_id = f"PD-{uuid4().hex[:10].upper()}"
        cfg = PDSessionConfig(
            session_id=session_id,
            case_id=data.case_id,
            pd_type=data.pd_type,
            preferred_language=data.preferred_language,
            registered_business_geo=data.registered_business_geo,
            collateral_geo=data.collateral_geo,
            dynamic_anomaly_questions=dynamic_questions,
        )
        db_session.add(
            VideoSession(
                session_id=session_id,
                case_id=data.case_id,
                status="STARTED",
                consent_captured=True,
                checklist_json={"pd_type": data.pd_type, "questions": dynamic_questions},
            )
        )
        await db_session.commit()
        return {"config": cfg.model_dump()}

    @post("/pd/sessions/complete")
    async def complete_pd_session(
        self, data: CompletePDSessionRequest, db_session: AsyncSession
    ) -> dict[str, Any]:
        # Fetch ground-truth financial metrics from PostgreSQL
        metrics_res = await db_session.execute(
            select(FinancialMetric).where(FinancialMetric.case_id == data.case_id)
        )
        metrics = metrics_res.scalar_one_or_none()
        gt_sales = float(metrics.avg_monthly_inflow) if metrics and metrics.avg_monthly_inflow else None
        gt_emi = float(metrics.existing_monthly_emi) if metrics and metrics.existing_monthly_emi else None

        fact_checks = verify_spoken_facts(
            spoken_monthly_sales=data.spoken_monthly_sales,
            ground_truth_monthly_sales=gt_sales,
            spoken_monthly_emi=data.spoken_monthly_emi,
            ground_truth_monthly_emi=gt_emi,
        )
        report: VideoPDReport = triage_pd_decision(
            session_id=data.session_id,
            case_id=data.case_id,
            biometrics=data.biometrics,
            fact_checks=fact_checks,
            snapshots=data.snapshots,
        )
        report.transcript = data.transcript

        sess_res = await db_session.execute(
            select(VideoSession).where(VideoSession.session_id == data.session_id)
        )
        sess = sess_res.scalar_one_or_none()
        if sess is not None:
            sess.status = report.overall_pd_status
            sess.checklist_json = report.model_dump()
            await db_session.commit()

        return report.model_dump()

    @post("/utcp/pd/geofence-check", tags=["utcp", "video_pd"])
    async def utcp_geofence_check(self, data: GeofenceCheckRequest) -> dict[str, Any]:
        return evaluate_geofence(
            captured_lat=data.captured_lat,
            captured_lng=data.captured_lng,
            target_lat=data.target_lat,
            target_lng=data.target_lng,
            zone_type=data.zone_type,
        )

    @post("/utcp/pd/verify-spoken-facts", tags=["utcp", "video_pd"])
    async def utcp_verify_spoken_facts(self, data: SpokenFactsRequest) -> dict[str, Any]:
        checks = verify_spoken_facts(
            spoken_monthly_sales=data.spoken_monthly_sales,
            ground_truth_monthly_sales=data.ground_truth_monthly_sales,
            spoken_monthly_emi=data.spoken_monthly_emi,
            ground_truth_monthly_emi=data.ground_truth_monthly_emi,
            transcript_timestamp_sec=data.transcript_timestamp_sec,
        )
        return {"fact_checks": [c.model_dump() for c in checks]}

    @post("/utcp/pd/evaluate-collateral-vision", tags=["utcp", "video_pd"])
    async def utcp_evaluate_vision(self, data: VisionEvalRequest) -> dict[str, Any]:
        return evaluate_collateral_vision(data.snapshots)

    @post("/pd/live-calls/schedule")
    async def schedule_live_call(
        self, data: ScheduleLiveCallRequest, db_session: AsyncSession
    ) -> dict[str, Any]:
        call_id = f"LIVE-{uuid4().hex[:10].upper()}"
        room_token = uuid4().hex[:16]
        payload = {
            "call_id": call_id,
            "case_id": data.case_id,
            "officer_name": data.officer_name,
            "mode": data.mode,
            "scheduled_slot": data.scheduled_slot or "IMMEDIATE",
            "duration_minutes": data.duration_minutes,
            "agenda_items": data.agenda_items,
            "custom_questions": data.custom_questions,
            "status": "INVITED" if data.mode == "SCHEDULED" else "LIVE_READY",
            "webrtc_join_url": f"/pd-live/{call_id}?token={room_token}",
        }
        db_session.add(
            VideoSession(
                session_id=call_id,
                case_id=data.case_id,
                status=payload["status"],
                consent_captured=False,
                checklist_json=payload,
            )
        )
        app_res = await db_session.execute(
            select(LoanApplication).where(LoanApplication.case_id == data.case_id)
        )
        app_row = app_res.scalar_one_or_none()
        if app_row is not None:
            db_session.add(
                Notification(
                    notification_id=f"NTF-{uuid4().hex[:10].upper()}",
                    case_id=data.case_id,
                    recipient_role="BORROWER",
                    channel="IN_APP",
                    message=f"Officer {data.officer_name} requested a {data.duration_minutes}-min Live Video Verification ({payload['scheduled_slot']}).",
                )
            )
        await db_session.commit()
        return payload

    @post("/pd/live-calls/{call_id:str}/respond")
    async def respond_live_call(
        self, call_id: str, data: RespondLiveCallRequest, db_session: AsyncSession
    ) -> dict[str, Any]:
        sess_res = await db_session.execute(
            select(VideoSession).where(VideoSession.session_id == call_id)
        )
        sess = sess_res.scalar_one_or_none()
        new_status = "CONFIRMED" if data.action == "ACCEPT" else "RESCHEDULE_PROPOSED"
        confirmed_slot = data.alternate_slot if data.action == "PROPOSE_ALTERNATE" else "ACCEPTED_ORIGINAL"
        if sess is not None:
            sess.status = new_status
            meta = dict(sess.checklist_json or {})
            meta["status"] = new_status
            meta["confirmed_slot"] = confirmed_slot
            sess.checklist_json = meta
            await db_session.commit()
        return {"call_id": call_id, "status": new_status, "confirmed_slot": confirmed_slot}

    @post("/pd/live-calls/{call_id:str}/complete")
    async def complete_live_call(
        self, call_id: str, data: CompleteLiveCallRequest, db_session: AsyncSession
    ) -> dict[str, Any]:
        sess_res = await db_session.execute(
            select(VideoSession).where(VideoSession.session_id == call_id)
        )
        sess = sess_res.scalar_one_or_none()
        final_status = "RESOLVED_BY_OFFICER_PD" if data.verification_satisfied else "FOLLOW_UP_REQUIRED"
        if sess is not None:
            sess.status = final_status
            meta = dict(sess.checklist_json or {})
            meta["status"] = final_status
            meta["verified_agenda_items"] = data.verified_agenda_items
            meta["officer_notes"] = data.officer_notes
            sess.checklist_json = meta
            await db_session.commit()
        return {
            "call_id": call_id,
            "status": final_status,
            "verified_agenda_items": data.verified_agenda_items,
            "officer_notes": data.officer_notes,
        }

    @get("/pd/live-calls/{case_id:str}")
    async def list_live_calls(self, case_id: str, db_session: AsyncSession) -> dict[str, Any]:
        res = await db_session.execute(
            select(VideoSession).where(VideoSession.case_id == case_id)
        )
        return {
            "sessions": [
                {
                    "session_id": s.session_id,
                    "status": s.status,
                    "details": s.checklist_json,
                }
                for s in res.scalars().all()
            ]
        }
