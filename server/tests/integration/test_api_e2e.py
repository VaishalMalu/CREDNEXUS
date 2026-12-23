"""End-to-End Integration Tests against the Litestar ASGI Application."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from litestar.testing import AsyncTestClient

from config import get_settings
from infrastructure.database.session import reset_engine


@pytest.mark.asyncio
async def test_full_underwriting_journey(tmp_path: Path):
    db_file = tmp_path / "test_crednexus.db"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["LLM_PRIMARY_PROVIDER"] = "deterministic_rules"
    os.environ["CAM_OUTPUT_DIR"] = str(tmp_path / "cams")
    os.environ["FILE_STORAGE_DIR"] = str(tmp_path / "uploads")
    get_settings.cache_clear()
    reset_engine()

    from main import create_app

    app = create_app()
    async with AsyncTestClient(app=app) as client:
        # 1. Health check
        r = await client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # 2. Login as Credit Officer
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "officer@crednexus.in", "password": "CredNexus@2026"},
        )
        assert login_res.status_code == 201
        officer_token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {officer_token}"}

        # 3. Create new MSME application
        create_res = await client.post(
            "/api/v1/applications/",
            headers=headers,
            json={
                "business_name": "Kaveri Precision Tools",
                "owner_name": "Meenakshi Sundaram",
                "sector": "Fabricated Metal Products",
                "vintage_years": 4.5,
                "annual_turnover_ttm_inr": 8_000_000,
                "requested_amount_inr": 900_000,
                "requested_tenure_months": 36,
            },
        )
        assert create_res.status_code == 201
        case_id = create_res.json()["case_id"]

        # 4. Run active underwriting agents (doc_verify_agent + cashflow_agent)
        run_res = await client.post(
            f"/api/v1/underwriting/cases/{case_id}/run",
            headers=headers,
            json={"changed_modules": None, "trigger": "e2e_test"},
        )
        assert run_res.status_code == 201
        execs = {e["agent_name"]: e["status"] for e in run_res.json()["executions"]}
        assert list(execs.keys()) == ["doc_verify_agent", "cashflow_agent"]
        assert execs["cashflow_agent"] in ("COMPLETED", "FALLBACK_APPLIED")

        # 5. Verify workspace reflects computed cash-flow summary
        ws_res = await client.get(f"/api/v1/underwriting/cases/{case_id}", headers=headers)
        assert ws_res.status_code == 200
        assert "cashflow_summary" in ws_res.json()

        # 6. Human Officer Approves & Posts to Mock Ledger
        dec_res = await client.post(
            f"/api/v1/underwriting/cases/{case_id}/decision",
            headers=headers,
            json={
                "decision": "APPROVE",
                "decision_reason": "Verified cash flows and clean compliance.",
                "approved_amount_inr": 900_000,
                "approved_tenure_months": 36,
                "approved_rate_pct": 10.75,
            },
        )
        assert dec_res.status_code == 201
        assert dec_res.json()["ledger_id"] is not None

        # 7. Multilingual Voice Interaction (Tamil)
        voice_res = await client.post(
            "/api/v1/voice/interact",
            headers=headers,
            json={"case_id": case_id, "language": "ta", "consent_captured": True, "message": "Status please"},
        )
        assert voice_res.status_code == 201
        assert voice_res.json()["language"] == "ta"

        # 8. Consent-based Video Verification + Officer Review
        vid_res = await client.post(
            "/api/v1/video/sessions",
            headers=headers,
            json={"case_id": case_id, "consent_captured": True, "language": "en"},
        )
        assert vid_res.status_code == 201
        vid_id = vid_res.json()["video_session_id"]
        rev_res = await client.post(
            f"/api/v1/video/sessions/{vid_id}/review",
            headers=headers,
            json={"review_status": "VERIFIED_BY_OFFICER", "notes": "Promoter & shop signage verified."},
        )
        assert rev_res.status_code == 201
        assert rev_res.json()["review_status"] == "VERIFIED_BY_OFFICER"
