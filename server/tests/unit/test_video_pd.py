"""Unit tests for Autonomous Video/Voice PD deterministic verification engine."""

from crednexus.modules.video_pd.engine import (
    evaluate_collateral_vision,
    evaluate_geofence,
    triage_pd_decision,
    verify_spoken_facts,
)
from crednexus.modules.video_pd.schemas import BiometricAndGeoTelemetry, VisionCheckpointFrame


def test_geofence_urban_pass_and_fail() -> None:
    ok = evaluate_geofence(13.0827, 80.2707, 13.0830, 80.2710, zone_type="URBAN")
    assert ok["geofence_passed"] is True
    assert ok["distance_meters"] < 250.0

    far = evaluate_geofence(13.0827, 80.2707, 13.1000, 80.2900, zone_type="URBAN")
    assert far["geofence_passed"] is False


def test_verify_spoken_facts_detects_shadow_debt_contradiction() -> None:
    checks = verify_spoken_facts(
        spoken_monthly_sales=1_200_000,
        ground_truth_monthly_sales=1_180_000,
        spoken_monthly_emi=0,
        ground_truth_monthly_emi=28_500,
        transcript_timestamp_sec=142,
    )
    assert len(checks) == 2
    assert checks[0].status == "CONSISTENT"
    assert checks[1].status == "CONTRADICTION"


def test_triage_decision_pass_and_escalate() -> None:
    bio_ok = BiometricAndGeoTelemetry(
        captured_lat=13.0827,
        captured_lng=80.2707,
        distance_meters_from_target=45.0,
        geofence_passed=True,
        liveness_score=0.96,
        face_match_score=0.94,
    )
    snap_ok = [
        VisionCheckpointFrame(
            snapshot_id="SNAP-1",
            checkpoint_stage="EXTERIOR_SIGNBOARD",
            timestamp_sec=240,
            gps_watermark="13.0827,80.2707",
            detected_objects=["signboard", "shop_front"],
            ocr_extracted_text="APEX PRECISION TOOLS",
            matches_application_record=True,
        )
    ]
    report_pass = triage_pd_decision("PD-1", "CASE-1", bio_ok, [], snap_ok)
    assert report_pass.overall_pd_status == "VERIFIED_PASS"

    checks_bad = verify_spoken_facts(1_200_000, 1_180_000, 0, 28_500, 142)
    report_esc = triage_pd_decision("PD-1", "CASE-1", bio_ok, checks_bad, snap_ok)
    assert report_esc.overall_pd_status == "ESCALATE_PHYSICAL_FIELD_VISIT"
    assert any("contradiction" in r.lower() for r in report_esc.triage_reasons)
