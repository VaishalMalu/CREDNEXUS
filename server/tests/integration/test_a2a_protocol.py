"""Integration tests for official A2A Agent Card discovery and JSON-RPC 2.0 lifecycle."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from litestar.testing import AsyncTestClient

from crednexus.infrastructure.database.session import reset_engine
from crednexus.shared.config import get_settings


@pytest.mark.asyncio
async def test_a2a_agent_card_and_jsonrpc_task_lifecycle(tmp_path: Path):
    db_file = tmp_path / "a2a_test.db"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["LLM_PRIMARY_PROVIDER"] = "deterministic_rules"
    os.environ["CAM_OUTPUT_DIR"] = str(tmp_path / "cams")
    os.environ["FILE_STORAGE_DIR"] = str(tmp_path / "uploads")
    get_settings.cache_clear()
    reset_engine()

    from api.main import create_app

    app = create_app()
    async with AsyncTestClient(app=app) as client:
        # 1. Agent Card discovery
        card_res = await client.get("/.well-known/agent.json")
        assert card_res.status_code == 200
        card = card_res.json()
        assert card["name"] == "CredNexus Underwriting Agent"
        assert card["url"].endswith("/a2a")
        assert any(s["id"] == "msme-underwriting-pipeline" for s in card["skills"])

        # 2. Dispatch dynamic A2A JSON-RPC tasks/send
        rpc_res = await client.post(
            "/a2a",
            json={
                "jsonrpc": "2.0",
                "id": "REQ_TEST_01",
                "method": "tasks/send",
                "params": {
                    "id": "TASK_TEST_01",
                    "sessionId": "SESS_TEST_01",
                    "message": {
                        "role": "user",
                        "parts": [
                            {"type": "text", "text": "Underwrite Kovai Precision Engineering"},
                            {
                                "type": "data",
                                "data": {
                                    "borrower": {
                                        "borrower_id": "MSME_A2A_01",
                                        "business_name": "Kovai Precision Engineering",
                                        "sector": "Precision Engineering",
                                        "vintage_years": 5.0,
                                        "annual_turnover_ttm_inr": 15_000_000,
                                        "requested_amount_inr": 2_000_000,
                                        "requested_tenure_months": 36,
                                    },
                                    "transactions": [
                                        {"txn_id": "T1", "txn_date": "2025-04-01", "credit": 1_250_000, "debit": 0, "balance": 300_000, "counterparty": "OEM_A", "is_cheque_return": 0}
                                    ],
                                    "bureau": {"promoter_bureau_score": 760, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 0},
                                    "kyc": {"kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
                                    "udyam": {"registration_status": "Active"},
                                },
                            },
                        ],
                    },
                },
            },
        )
        assert rpc_res.status_code in (200, 201)
        body = rpc_res.json()
        assert body["error"] is None
        task = body["result"]
        assert task["status"]["state"] == "completed"
        assert [h["state"] for h in task["history"]] == ["submitted", "working", "completed"]
        assert len(task["artifacts"]) == 1
        data_part = next(p for p in task["artifacts"][0]["parts"] if p["type"] == "data")
        assert data_part["data"]["financial_metrics"]["nayak_mpbf_limit_inr"] == 3_000_000.0
        assert data_part["data"]["a2a_messages_count"] == 14

        # 3. Verify tasks/get
        get_res = await client.get("/a2a/tasks/TASK_TEST_01")
        assert get_res.status_code == 200
        assert get_res.json()["id"] == "TASK_TEST_01"

        # 4. Verify UTCP Discovery Manual & Role-Scoped UtcpClient
        utcp_res = await client.get("/utcp")
        assert utcp_res.status_code == 200
        manual = utcp_res.json()
        assert manual["utcp_version"] == "1.0.0"
        assert len(manual["tools"]) == 6

        from crednexus.agents.utcp_client import UtcpClient

        utcp = UtcpClient(env_vars={"SERVICE_TOKEN": "tok_123"})
        fraud_tools = utcp.filter_tools_for_agent(manual, "fraud_agent")
        assert [t["name"] for t in fraud_tools] == ["investigate_fraud_graph"]
        assert utcp.resolve_headers({"Authorization": "Bearer ${SERVICE_TOKEN}"})["Authorization"] == "Bearer tok_123"
