"""Account Aggregator (AA), Real-Time SSE Streaming, and Gov/Private Policy Intelligence Routes."""

from __future__ import annotations

import asyncio
import csv
import json
from collections.abc import AsyncGenerator
from pathlib import Path

from litestar import Controller, Request, get, post
from litestar.response import ServerSentEvent
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.agents.agno_runtime import AGNO_AVAILABLE
from crednexus.agents.orchestrator.master_orchestrator import PIPELINE_ORDER, MasterUnderwritingOrchestrator
from crednexus.infrastructure.database.models import LendingPolicyORM, SectorBenchmarkORM
from crednexus.infrastructure.integrations.account_aggregator import (
    create_aa_consent_handle,
    fetch_aa_financial_information,
)
from crednexus.infrastructure.integrations.digilocker import fetch_digilocker_documents
from crednexus.shared.config import get_settings

from .dependencies import get_current_user
from .routes_underwriting import _load_case_context


class AAConsentRequest(BaseModel):
    case_id: str
    fi_types: list[str] = Field(default_factory=lambda: ["DEPOSIT", "GSTR", "ITR", "BUREAU"])
    consent_approved: bool = True


class AAFetchRequest(BaseModel):
    case_id: str
    consent_id: str


class DigiLockerFetchRequest(BaseModel):
    case_id: str
    consent_approved: bool = True


class AccountAggregatorController(Controller):
    path = "/api/v1/aa"

    @post("/consent")
    async def create_consent(
        self, request: Request, data: AAConsentRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        return await create_aa_consent_handle(
            db_session,
            case_id=data.case_id,
            actor_id=user.user_id,
            fi_types=data.fi_types,
            consent_approved=data.consent_approved,
        )

    @post("/fetch")
    async def fetch_fi_data(
        self, request: Request, data: AAFetchRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        return await fetch_aa_financial_information(
            db_session,
            case_id=data.case_id,
            consent_id=data.consent_id,
            actor_id=user.user_id,
        )

    @post("/digilocker/fetch")
    async def fetch_digilocker(
        self, request: Request, data: DigiLockerFetchRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        return await fetch_digilocker_documents(
            db_session,
            case_id=data.case_id,
            actor_id=user.user_id,
            consent_approved=data.consent_approved,
        )

    @get("/policy-intelligence")
    async def get_gov_and_private_policy_intelligence(
        self, request: Request, db_session: AsyncSession
    ) -> dict:
        get_current_user(request)
        settings = get_settings()
        indian_pack_dir = Path(settings.dataset_dir).parent / "crednexus_indian_dataset"

        public_context: list[dict] = []
        ctx_file = indian_pack_dir / "public_india_context.csv"
        if ctx_file.exists():
            with ctx_file.open("r", encoding="utf-8") as f:
                public_context = list(csv.DictReader(f))

        public_sources: list[dict] = []
        src_file = indian_pack_dir / "public_source_registry.csv"
        if src_file.exists():
            with src_file.open("r", encoding="utf-8") as f:
                public_sources = list(csv.DictReader(f))

        policies = (await db_session.execute(select(LendingPolicyORM))).scalars().all()
        gov_regulatory_policies = [
            {
                "policy_id": p.policy_id,
                "category": p.category,
                "parameter": p.parameter,
                "operator": p.operator,
                "threshold": p.threshold,
                "unit": p.unit,
                "rule_text": p.rule_text,
                "source_type": p.source_type,
            }
            for p in policies
            if "Regulatory" in p.source_type
        ]
        private_bank_policies = [
            {
                "policy_id": p.policy_id,
                "category": p.category,
                "parameter": p.parameter,
                "operator": p.operator,
                "threshold": p.threshold,
                "unit": p.unit,
                "severity": p.severity,
                "rule_text": p.rule_text,
                "source_type": p.source_type,
            }
            for p in policies
            if "Regulatory" not in p.source_type
        ]
        benchmarks = (await db_session.execute(select(SectorBenchmarkORM))).scalars().all()

        return {
            "agno_runtime_available": AGNO_AVAILABLE,
            "public_india_context": public_context,
            "public_source_registry": public_sources,
            "gov_regulatory_policies": gov_regulatory_policies,
            "private_lender_policies": private_bank_policies,
            "sector_benchmarks": [
                {
                    "sector": b.sector,
                    "sample_count": b.sample_count,
                    "median_dscr": float(b.median_dscr or 0),
                    "median_current_ratio": float(b.median_current_ratio or 0),
                    "approval_rate": float(b.approval_rate or 0),
                }
                for b in benchmarks
            ],
        }

    @get("/stream/{case_id:str}")
    async def stream_underwriting_events(
        self, request: Request, case_id: str, db_session: AsyncSession
    ) -> ServerSentEvent:
        """Real-time SSE stream emitting live stage-by-stage agent progress."""
        get_current_user(request)
        app, ctx = await _load_case_context(db_session, case_id)

        async def event_generator() -> AsyncGenerator[str, None]:
            orch = MasterUnderwritingOrchestrator()
            yield f"data: {json.dumps({'stage': 'ORCHESTRATOR_START', 'case_id': case_id, 'agno_enabled': AGNO_AVAILABLE})}\n\n"
            bb = await orch.run_case(
                case_id=case_id,
                borrower_id=app.borrower_id,
                context=ctx,
                loop_no=app.rework_loop_count,
                trigger="realtime_sse_stream",
            )
            for idx, run in enumerate(bb.execution_history):
                payload = {
                    "stage": PIPELINE_ORDER[idx] if idx < len(PIPELINE_ORDER) else run.agent_name,
                    "agent": run.agent_name,
                    "status": run.status.value,
                    "duration_ms": run.duration_ms,
                    "model": f"{run.model_provider}/{run.model_name}",
                }
                yield f"data: {json.dumps(payload)}\n\n"
                await asyncio.sleep(0.05)
            yield f"data: {json.dumps({'stage': 'COMPLETED', 'case_id': case_id, 'cam_id': bb.cam_summary.get('cam_id')})}\n\n"

        return ServerSentEvent(event_generator())
