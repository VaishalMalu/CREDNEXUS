"""Litestar controller & UTCP endpoints for Autonomous Video/Voice PD."""

from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4

from litestar import Controller, get, post
from pydantic import BaseModel, Field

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
    open_a2a_objections: list[str] = Field(default_factory=list)


class CompletePDSessionRequest(BaseModel):
    session_id: str
    case_id: str
    biometrics: BiometricAndGeoTelemetry
    snapshots: list[VisionCheckpointFrame] = Field(default_factory=list)
    transcript: list[TranscriptTurn] = Field(default_factory=list)
    spoken_monthly_sales: float | None = None
    ground_truth_monthly_sales: float | None = None
    spoken_monthly_emi: float | None = None
    ground_truth_monthly_emi: float | None = None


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
    async def start_pd_session(self, data: StartPDSessionRequest) -> dict[str, Any]:
        session_id = f"PD-{uuid4().hex[:10].upper()}"
        cfg = PDSessionConfig(
            session_id=session_id,
            case_id=data.case_id,
            pd_type=data.pd_type,
            preferred_language=data.preferred_language,
            registered_business_geo=data.registered_business_geo,
            collateral_geo=data.collateral_geo,
            dynamic_anomaly_questions=data.open_a2a_objections,
        )
        phases = [
            {"phase": 1, "name": "Geotag, Liveness & Identity Lock", "duration_sec": "0:00-1:30"},
            {"phase": 2, "name": "Dynamic Anomaly-Driven Business Q&A", "duration_sec": "1:30-4:00"},
            {"phase": 3, "name": "Guided Camera Walkthrough (Premises / Stock / Land)", "duration_sec": "4:00-7:00"},
            {"phase": 4, "name": "Bilingual Transcription & Fact-Check", "duration_sec": "Post-Call"},
        ]
        return {"config": cfg.model_dump(), "phases": phases}

    @post("/pd/sessions/complete")
    async def complete_pd_session(self, data: CompletePDSessionRequest) -> dict[str, Any]:
        fact_checks = verify_spoken_facts(
            spoken_monthly_sales=data.spoken_monthly_sales,
            ground_truth_monthly_sales=data.ground_truth_monthly_sales,
            spoken_monthly_emi=data.spoken_monthly_emi,
            ground_truth_monthly_emi=data.ground_truth_monthly_emi,
        )
        report: VideoPDReport = triage_pd_decision(
            session_id=data.session_id,
            case_id=data.case_id,
            biometrics=data.biometrics,
            fact_checks=fact_checks,
            snapshots=data.snapshots,
        )
        report.transcript = data.transcript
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

    @get("/pd/demo-scenarios")
    async def list_demo_scenarios(self) -> dict[str, Any]:
        return {
            "scenarios": [
                {
                    "id": "DEMO-1-FAST-TRACK",
                    "title": "Clean Fast-Track MSME",
                    "loan_amount_inr": 1800000,
                    "preferred_language": "ta-IN",
                    "pd_type": "MSME_BUSINESS_PD",
                    "expected_outcome": "VERIFIED_PASS",
                    "summary": "96% GST-to-bank match, clean Tamil/English Video PD shop walkthrough, fast approval under RBI INR 20L collateral-free rule.",
                },
                {
                    "id": "DEMO-2-SHADOW-DEBT",
                    "title": "Thin-File MSME with Hidden Shadow Debt",
                    "loan_amount_inr": 2500000,
                    "preferred_language": "en-IN",
                    "pd_type": "MSME_BUSINESS_PD",
                    "expected_outcome": "COUNTER_OFFER_16_5L",
                    "summary": "Unrecorded weekly fintech EMI discovered; initial INR 25L request restructured into compliant INR 16.5L Debt-Consolidation Counter-Offer.",
                },
                {
                    "id": "DEMO-3-CIRCULAR-FRAUD",
                    "title": "Circular Trading Fraud & Prompt-Injection Attempt",
                    "loan_amount_inr": 3000000,
                    "preferred_language": "hi-IN",
                    "pd_type": "MSME_BUSINESS_PD",
                    "expected_outcome": "REJECTED_FRAUD_BLOCKED",
                    "summary": "Prompt-injection override blocked; 3-hop circular loop inflating sales by 38% detected; disbursal hard-blocked.",
                },
                {
                    "id": "DEMO-4-LAND-CONTRADICTION",
                    "title": "Land/Property-Backed Loan with Video PD Contradiction",
                    "loan_amount_inr": 3500000,
                    "preferred_language": "ta-IN",
                    "pd_type": "LAND_PROPERTY_COLLATERAL_PD",
                    "expected_outcome": "ESCALATE_PHYSICAL_FIELD_VISIT",
                    "summary": "Video PD GPS shows borrower 14 km away and camera reveals undeclared commercial tenant; triggers Physical Field Verification ticket.",
                },
            ]
        }

    @post("/pd/live-calls/schedule")
    async def schedule_live_call(self, data: ScheduleLiveCallRequest) -> dict[str, Any]:
        call_id = f"LIVE-{uuid4().hex[:10].upper()}"
        room_token = uuid4().hex[:16]
        return {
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
            "borrower_notification": f"Officer {data.officer_name} requested a {data.duration_minutes}-min Live Video Verification ({data.scheduled_slot or 'Instant'}).",
        }

    @post("/pd/live-calls/{call_id:str}/respond")
    async def respond_live_call(self, call_id: str, data: RespondLiveCallRequest) -> dict[str, Any]:
        return {
            "call_id": call_id,
            "status": "CONFIRMED" if data.action == "ACCEPT" else "RESCHEDULE_PROPOSED",
            "confirmed_slot": data.alternate_slot if data.action == "PROPOSE_ALTERNATE" else "ACCEPTED_ORIGINAL",
        }

    @post("/pd/live-calls/{call_id:str}/complete")
    async def complete_live_call(self, call_id: str, data: CompleteLiveCallRequest) -> dict[str, Any]:
        return {
            "call_id": call_id,
            "status": "RESOLVED_BY_OFFICER_PD" if data.verification_satisfied else "FOLLOW_UP_REQUIRED",
            "verified_agenda_items": data.verified_agenda_items,
            "officer_notes": data.officer_notes,
            "cam_section": "Live Officer Video Verification",
        }
