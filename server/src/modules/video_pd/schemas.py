"""Pydantic v2 schemas for Autonomous Video & Voice PD and Field/Collateral Verification."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class PDSessionConfig(BaseModel):
    session_id: str
    case_id: str
    pd_type: Literal["MSME_BUSINESS_PD", "LAND_PROPERTY_COLLATERAL_PD", "HYBRID_BOTH"] = "MSME_BUSINESS_PD"
    preferred_language: Literal["ta-IN", "hi-IN", "en-IN"] = "en-IN"
    registered_business_geo: GeoPoint
    collateral_geo: GeoPoint | None = None
    dynamic_anomaly_questions: list[str] = Field(default_factory=list)


class BiometricAndGeoTelemetry(BaseModel):
    captured_lat: float = Field(..., ge=-90.0, le=90.0)
    captured_lng: float = Field(..., ge=-180.0, le=180.0)
    distance_meters_from_target: float = Field(0.0, ge=0.0)
    geofence_passed: bool = False
    liveness_score: float = Field(..., ge=0.0, le=1.0)
    face_match_score: float = Field(..., ge=0.0, le=1.0)
    off_camera_coaching_detected: bool = False
    spoof_screen_detected: bool = False


class VisionCheckpointFrame(BaseModel):
    snapshot_id: str
    checkpoint_stage: Literal[
        "EXTERIOR_SIGNBOARD",
        "INTERIOR_STOCK_MACHINERY",
        "LAND_BOUNDARY_AND_ROAD",
        "OCCUPANCY_STATUS",
    ]
    timestamp_sec: int = Field(..., ge=0)
    gps_watermark: str
    detected_objects: list[str] = Field(default_factory=list)
    ocr_extracted_text: str = ""
    matches_application_record: bool = True
    vision_notes: str = ""


class TranscriptTurn(BaseModel):
    turn_id: str
    timestamp_sec: int = Field(..., ge=0)
    speaker: Literal["AI_AVATAR", "BORROWER"]
    language_code: Literal["ta-IN", "hi-IN", "en-IN"] = "en-IN"
    original_transcript: str
    english_translation: str
    linked_question_category: str = "GENERAL"


class SpokenVsDocumentCheck(BaseModel):
    metric_name: str
    borrower_spoken_claim: str
    blackboard_ground_truth: str
    variance_pct: float = 0.0
    status: Literal["CONSISTENT", "MINOR_VARIANCE", "CONTRADICTION"]
    transcript_timestamp_sec: int = Field(0, ge=0)


class VideoPDReport(BaseModel):
    session_id: str
    case_id: str
    overall_pd_status: Literal[
        "VERIFIED_PASS",
        "CONDITIONAL_CLARIFICATION",
        "ESCALATE_PHYSICAL_FIELD_VISIT",
    ]
    triage_reasons: list[str] = Field(default_factory=list)
    biometrics: BiometricAndGeoTelemetry
    snapshots: list[VisionCheckpointFrame] = Field(default_factory=list)
    transcript: list[TranscriptTurn] = Field(default_factory=list)
    fact_checks: list[SpokenVsDocumentCheck] = Field(default_factory=list)
    summary_for_cam: str
