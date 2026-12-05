"""Litestar controller & UTCP endpoints for Autonomous Video/Voice PD."""

from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4

from litestar import Controller, post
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
