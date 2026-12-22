"""Comprehensive API, RBAC, Invalid Input, and Scenario A-F Integration Tests."""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import pytest
from litestar.testing import AsyncTestClient

from crednexus.infrastructure.database.session import get_engine, reset_engine
from crednexus.shared.config import get_settings


@pytest.mark.asyncio
async def test_all_endpoints_and_scenarios_a_to_f(tmp_path: Path):
    db_file = tmp_path / "audit_e2e.db"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["LLM_PRIMARY_PROVIDER"] = "deterministic_rules"
    os.environ["CAM_OUTPUT_DIR"] = str(tmp_path / "cams")
    os.environ["FILE_STORAGE_DIR"] = str(tmp_path / "uploads")
    get_settings.cache_clear()
    reset_engine()

    from api.main import create_app

    app = create_app()
    async with AsyncTestClient(app=app) as client:
        # 1. Invalid login -> 401
        bad_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "officer@crednexus.in", "password": "WrongPassword123"},
        )
        assert bad_login.status_code == 401

        # 2. Unauthenticated access -> 401
        unauth = await client.get("/api/v1/applications/")
        assert unauth.status_code == 401

        # 3. Login as Officer, Borrower, Admin
        off_tok = (await client.post("/api/v1/auth/login", json={"email": "officer@crednexus.in", "password": "CredNexus@2026"})).json()["access_token"]
        bor_tok = (await client.post("/api/v1/auth/login", json={"email": "borrower@crednexus.in", "password": "CredNexus@2026"})).json()["access_token"]
        adm_tok = (await client.post("/api/v1/auth/login", json={"email": "admin@crednexus.in", "password": "CredNexus@2026"})).json()["access_token"]

        off_h = {"Authorization": f"Bearer {off_tok}"}
        bor_h = {"Authorization": f"Bearer {bor_tok}"}
        adm_h = {"Authorization": f"Bearer {adm_tok}"}

        # 4. RBAC: Borrower cannot run underwriting or approve or view admin monitoring
        assert (await client.post("/api/v1/underwriting/cases/CASE00001/run", headers=bor_h, json={})).status_code == 403
        assert (await client.post("/api/v1/underwriting/cases/CASE00001/decision", headers=bor_h, json={"decision": "APPROVE", "decision_reason": "Self approve"})).status_code == 403
        assert (await client.get("/api/v1/admin/monitoring", headers=bor_h)).status_code == 403

        # 5. Scenario B (Dataset Fraud/Stressed Case CASE00003 = gst_underreport)
        ws_b = await client.get("/api/v1/underwriting/cases/CASE00003", headers=off_h)
        assert ws_b.status_code == 200
        run_b = await client.post("/api/v1/underwriting/cases/CASE00003/run", headers=off_h, json={})
        assert run_b.status_code == 201

        # 6. Scenario C (Evidence gap -> Document upload -> Delta Recalculation)
        gap_res = await client.post(
            "/api/v1/underwriting/cases/CASE00003/evidence-gaps",
            headers=off_h,
            json={
                "gap_type": "GST_BANK_MISMATCH",
                "severity": "High",
                "description": "GSTR-3B below bank credits",
                "required_evidence": "Sales ledger CSV",
                "affected_module": "gst_reconciliation",
            },
        )
        assert gap_res.status_code == 201
        gap_id = gap_res.json()["gap_id"]

        # Upload invalid empty file -> 422
        empty_up = await client.post(
            "/api/v1/documents/upload?case_id=CASE00003&doc_type=GST_RETURN",
            headers=off_h,
            files={"data": ("empty.csv", b"", "text/csv")},
        )
        assert empty_up.status_code == 422

        # Upload valid CSV -> 201, duplicate upload -> is_duplicate=True
        csv_bytes = b"period,taxable_value\n2025-03,1250000\n"
        up1 = await client.post(
            f"/api/v1/documents/upload?case_id=CASE00003&doc_type=GST_RETURN&linked_gap_id={gap_id}",
            headers=off_h,
            files={"data": ("sales_ledger.csv", csv_bytes, "text/csv")},
        )
        assert up1.status_code == 201
        assert up1.json()["is_duplicate"] is False

        up2 = await client.post(
            "/api/v1/documents/upload?case_id=CASE00003&doc_type=GST_RETURN",
            headers=off_h,
            files={"data": ("sales_ledger_copy.csv", csv_bytes, "text/csv")},
        )
        assert up2.status_code == 201
        assert up2.json()["is_duplicate"] is True

        # Trigger selective Delta Recalculation
        delta_res = await client.post(
            "/api/v1/underwriting/cases/CASE00003/run",
            headers=off_h,
            json={"changed_modules": ["gst_reconciliation"], "trigger": "gap_resolved"},
        )
        assert delta_res.status_code == 201
        statuses = {e["agent_name"]: e["status"] for e in delta_res.json()["executions"]}
        assert statuses["document_agent"] == "SKIPPED_UNCHANGED"
        assert statuses["fraud_agent"] == "SKIPPED_UNCHANGED"

        # 7. Financial Simulator endpoint
        sim_res = await client.post(
            "/api/v1/underwriting/cases/CASE00003/simulate",
            headers=off_h,
            json={"requested_amount_inr": 1000000, "tenure_months": 36, "annual_rate_pct": 11.0, "cashflow_stress_pct": 15.0},
        )
        assert sim_res.status_code == 201
        assert sim_res.json()["proposed_emi_inr"] > 0

        # 8. Admin endpoints (policies, monitoring, audit logs, users)
        assert (await client.get("/api/v1/admin/policies", headers=adm_h)).status_code == 200
        assert (await client.put("/api/v1/admin/policies/POL009", headers=adm_h, json={"threshold": "1.25", "is_active": True})).status_code == 200
        assert (await client.get("/api/v1/admin/monitoring", headers=adm_h)).status_code == 200
        assert (await client.get("/api/v1/admin/audit-logs", headers=adm_h)).status_code == 200
        assert (await client.get("/api/v1/admin/users", headers=adm_h)).status_code == 200
        assert (await client.get("/api/v1/applications/products", headers=bor_h)).status_code == 200

        # 9. Account Aggregator (AA) Consent & Fetch + Gov/Private Policy Intelligence
        aa_c = await client.post(
            "/api/v1/aa/consent",
            headers=bor_h,
            json={"case_id": "CASE00001", "consent_approved": True},
        )
        assert aa_c.status_code == 201
        aa_f = await client.post(
            "/api/v1/aa/fetch",
            headers=bor_h,
            json={"case_id": "CASE00001", "consent_id": aa_c.json()["consent_id"]},
        )
        assert aa_f.status_code == 201
        assert len(aa_f.json()["fip_sources_fetched"]) == 4

        intel_res = await client.get("/api/v1/aa/policy-intelligence", headers=adm_h)
        assert intel_res.status_code == 200
        assert intel_res.json()["agno_runtime_available"] is True
        assert len(intel_res.json()["gov_regulatory_policies"]) >= 1

        # 10. DigiLocker pull & wrong-type document upload rejection/flagging
        dgl_res = await client.post(
            "/api/v1/aa/digilocker/fetch",
            headers=bor_h,
            json={"case_id": "CASE00001", "consent_approved": True},
        )
        assert dgl_res.status_code == 201
        assert len(dgl_res.json()["pulled_documents"]) >= 1

        bad_doc = await client.post(
            "/api/v1/documents/upload?case_id=CASE00003&doc_type=BANK_STATEMENT",
            headers=off_h,
            files={"data": ("slide.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82", "image/png")},
        )
        assert bad_doc.status_code == 201
        bad_doc_payload = bad_doc.json()
        assert bad_doc_payload["processing_status"] == "QUEUED"
        bad_doc_id = bad_doc_payload["document_id"]

        terminal_statuses = {"EXTRACTED", "NEEDS_REVIEW", "FAILED"}
        status_payload = None
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            status_res = await client.get(f"/api/v1/documents/{bad_doc_id}/status", headers=off_h)
            assert status_res.status_code == 200
            candidate = status_res.json()
            if candidate["processing_status"] in terminal_statuses:
                status_payload = candidate
                break
            await asyncio.sleep(0.05)

        assert status_payload is not None, (
            f"Document '{bad_doc_id}' did not reach a terminal status within 10s"
        )
        assert status_payload["processing_status"] == "NEEDS_REVIEW"
        assert status_payload["ocr_confidence"] < 0.5

        extraction_res = await client.get(f"/api/v1/documents/{bad_doc_id}/extraction", headers=off_h)
        assert extraction_res.status_code == 200
        extraction_payload = extraction_res.json()["extraction"]
        assert extraction_payload["doc_type_match"] is False
        assert extraction_payload["ocr_confidence"] < 0.5

    await get_engine().dispose()
    reset_engine()
