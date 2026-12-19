"""Unit tests for SupabaseDocumentRepository using httpx.MockTransport."""

from __future__ import annotations

import httpx
import pytest

from agents.doc_verify.repositories.supabase_repo import SupabaseDocumentRepository
from database.supabase import SupabaseRestClient
from shared.audit import build_audit_event
from shared.exceptions import ApplicationNotFoundError


@pytest.mark.asyncio
async def test_supabase_repo_fetch_and_persist():
    recorded_writes: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        if request.method == "GET":
            if table == "loan_applications":
                if "APP_MISSING" in str(request.url.params):
                    return httpx.Response(200, json=[])
                return httpx.Response(
                    200,
                    json=[
                        {
                            "case_id": "APP_SUPA_1",
                            "borrower_id": "BRW_S1",
                            "requested_amount_inr": 1500000,
                            "status": "DOCUMENT_INTAKE",
                        }
                    ],
                )
            if table == "borrowers":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "borrower_id": "BRW_S1",
                            "business_name": "Delta Engineering",
                            "constitution": "Proprietorship",
                            "annual_turnover_ttm_inr": 8000000,
                        }
                    ],
                )
            if table == "documents":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "document_id": "DOC_S1",
                            "case_id": "APP_SUPA_1",
                            "borrower_id": "BRW_S1",
                            "doc_type": "PAN",
                            "file_name": "pan.pdf",
                            "ocr_confidence": 0.94,
                            "sha256": "abc123",
                            "extracted_payload": {"pan_number": "AABCP1234F", "name": "Ravi Kumar"},
                        }
                    ],
                )
            if table == "document_versions":
                return httpx.Response(
                    200,
                    json=[{"document_id": "DOC_S1", "version_number": 1, "page_count": 1}],
                )
            return httpx.Response(200, json=[])

        if request.method == "POST":
            recorded_writes.append((request.method, table))
            return httpx.Response(201, text="")

        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        client_wrapper = SupabaseRestClient(
            supabase_url="https://example.supabase.co",
            supabase_key="test-service-key",
            http_client=client,
        )
        repo = SupabaseDocumentRepository(client_wrapper)
        ctx = await repo.get_application_context("APP_SUPA_1")
        assert ctx.application_id == "APP_SUPA_1"
        assert ctx.borrower.business_name == "Delta Engineering"
        assert len(ctx.documents) == 1
        assert ctx.documents[0].page_count == 1

        ev = build_audit_event(application_id="APP_SUPA_1", action="TEST_EVENT")
        await repo.append_audit_event(ev)
        assert ("POST", "document_verification_audit_logs") in recorded_writes

        with pytest.raises(ApplicationNotFoundError):
            await repo.get_application_context("APP_MISSING")
