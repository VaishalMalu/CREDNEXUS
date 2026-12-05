"""Deterministic UTCP verification engine for Video/Voice PD & Collateral Verification."""

from __future__ import annotations

import math
from typing import Literal

from crednexus.modules.video_pd.schemas import (
    BiometricAndGeoTelemetry,
    SpokenVsDocumentCheck,
    VideoPDReport,
    VisionCheckpointFrame,
)


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 2)


def evaluate_geofence(
    captured_lat: float,
    captured_lng: float,
    target_lat: float,
    target_lng: float,
    zone_type: Literal["URBAN", "INDUSTRIAL_RURAL"] = "URBAN",
) -> dict[str, float | bool | str]:
    """Check whether live GPS is within 250m (urban) or 500m (industrial/rural) of target."""
    max_meters = 250.0 if zone_type == "URBAN" else 500.0
    distance = haversine_meters(captured_lat, captured_lng, target_lat, target_lng)
    passed = distance <= max_meters
    return {
        "distance_meters": distance,
        "max_allowed_meters": max_meters,
        "geofence_passed": passed,
        "zone_type": zone_type,
    }


def verify_spoken_facts(
    spoken_monthly_sales: float | None,
    ground_truth_monthly_sales: float | None,
    spoken_monthly_emi: float | None,
    ground_truth_monthly_emi: float | None,
    transcript_timestamp_sec: int = 0,
) -> list[SpokenVsDocumentCheck]:
    """Deterministically compare spoken borrower claims against Blackboard ground truth."""
    checks: list[SpokenVsDocumentCheck] = []

    if spoken_monthly_sales is not None and ground_truth_monthly_sales is not None and ground_truth_monthly_sales > 0:
        variance = abs(spoken_monthly_sales - ground_truth_monthly_sales) / ground_truth_monthly_sales * 100.0
        status: Literal["CONSISTENT", "MINOR_VARIANCE", "CONTRADICTION"] = (
            "CONSISTENT" if variance <= 15.0 else ("MINOR_VARIANCE" if variance <= 25.0 else "CONTRADICTION")
        )
        checks.append(
            SpokenVsDocumentCheck(
                metric_name="Monthly Turnover",
                borrower_spoken_claim=f"INR {spoken_monthly_sales:,.0f}",
                blackboard_ground_truth=f"INR {ground_truth_monthly_sales:,.0f}",
                variance_pct=round(variance, 2),
                status=status,
                transcript_timestamp_sec=transcript_timestamp_sec,
            )
        )

    if spoken_monthly_emi is not None and ground_truth_monthly_emi is not None:
        if ground_truth_monthly_emi > 0 and spoken_monthly_emi == 0:
            checks.append(
                SpokenVsDocumentCheck(
                    metric_name="Existing EMIs",
                    borrower_spoken_claim="INR 0 (Denied existing debt)",
                    blackboard_ground_truth=f"INR {ground_truth_monthly_emi:,.0f}",
                    variance_pct=100.0,
                    status="CONTRADICTION",
                    transcript_timestamp_sec=transcript_timestamp_sec,
                )
            )
        elif ground_truth_monthly_emi > 0:
            variance = abs(spoken_monthly_emi - ground_truth_monthly_emi) / ground_truth_monthly_emi * 100.0
            status = "CONSISTENT" if variance <= 15.0 else ("MINOR_VARIANCE" if variance <= 25.0 else "CONTRADICTION")
            checks.append(
                SpokenVsDocumentCheck(
                    metric_name="Existing EMIs",
                    borrower_spoken_claim=f"INR {spoken_monthly_emi:,.0f}",
                    blackboard_ground_truth=f"INR {ground_truth_monthly_emi:,.0f}",
                    variance_pct=round(variance, 2),
                    status=status,
                    transcript_timestamp_sec=transcript_timestamp_sec,
                )
            )

    return checks


def evaluate_collateral_vision(
    snapshots: list[VisionCheckpointFrame],
) -> dict[str, bool | int | list[str]]:
    """Evaluate structured vision checkpoints for MSME premises or land/property collateral."""
    mismatches = [s.snapshot_id for s in snapshots if not s.matches_application_record]
    return {
        "total_snapshots": len(snapshots),
        "vision_passed": len(snapshots) > 0 and len(mismatches) == 0,
        "mismatched_snapshot_ids": mismatches,
    }


def triage_pd_decision(
    session_id: str,
    case_id: str,
    biometrics: BiometricAndGeoTelemetry,
    fact_checks: list[SpokenVsDocumentCheck],
    snapshots: list[VisionCheckpointFrame],
) -> VideoPDReport:
    """Deterministic rule engine deciding VERIFIED_PASS vs ESCALATE_PHYSICAL_FIELD_VISIT."""
    reasons: list[str] = []

    if not biometrics.geofence_passed:
        reasons.append(f"GPS geofence breach ({biometrics.distance_meters_from_target:.1f}m from target)")
    if biometrics.liveness_score < 0.85:
        reasons.append(f"Liveness score below threshold ({biometrics.liveness_score:.2f} < 0.85)")
    if biometrics.off_camera_coaching_detected or biometrics.spoof_screen_detected:
        reasons.append("Anti-coercion or spoof-screen check failed")

    contradictions = [c for c in fact_checks if c.status == "CONTRADICTION"]
    if contradictions:
        reasons.append(f"{len(contradictions)} spoken-vs-document contradiction(s) detected")

    vision_eval = evaluate_collateral_vision(snapshots)
    if snapshots and not vision_eval["vision_passed"]:
        reasons.append("Premises/collateral vision checkpoint mismatch")

    if reasons:
        status: Literal["VERIFIED_PASS", "CONDITIONAL_CLARIFICATION", "ESCALATE_PHYSICAL_FIELD_VISIT"] = (
            "ESCALATE_PHYSICAL_FIELD_VISIT"
        )
        summary = f"Video PD escalated to physical field visit: {'; '.join(reasons)}."
    else:
        status = "VERIFIED_PASS"
        summary = "Video PD passed all deterministic geofence, liveness, vision, and spoken-fact checks."

    return VideoPDReport(
        session_id=session_id,
        case_id=case_id,
        overall_pd_status=status,
        triage_reasons=reasons,
        biometrics=biometrics,
        snapshots=snapshots,
        fact_checks=fact_checks,
        summary_for_cam=summary,
    )
