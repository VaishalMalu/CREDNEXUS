"""Account Aggregator (AA) Consent & FIP Fetch Adapter (Sahamati-aligned POC).

In production, this adapter integrates with a licensed RBI-regulated Account Aggregator
(Finvu, OneMoney, CAMSFinserv, etc.). In the POC, it enforces explicit borrower consent,
creates an AA consent artefact, and fetches the borrower's verified FIP records from the database.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    BankTransactionORM,
    BureauRecordORM,
    GstReturnORM,
    ItrRecordORM,
    LoanApplicationORM,
)
from crednexus.modules.approval_audit.application.services.audit_service import append_audit_event
from crednexus.shared.exceptions import NotFoundError, ValidationError


async def create_aa_consent_handle(
    session: AsyncSession,
    *,
    case_id: str,
    actor_id: str,
    fi_types: list[str],
    consent_approved: bool,
) -> dict[str, Any]:
    if not consent_approved:
        raise ValidationError("Explicit borrower consent is mandatory for Account Aggregator data fetch.")

    app = (
        await session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
    ).scalar_one_or_none()
    if not app:
        raise NotFoundError(f"Case '{case_id}' not found.")

    consent_id = f"AA_CNS_{uuid.uuid4().hex[:10].upper()}"
    handle = f"{app.borrower_id.lower()}@crednexus.aa"

    await append_audit_event(
        session,
        case_id=case_id,
        borrower_id=app.borrower_id,
        actor_type="BORROWER",
        actor_id=actor_id,
        action="AA_CONSENT_APPROVED",
        entity_ref=consent_id,
        payload={"fi_types": fi_types, "aa_handle": handle, "mode": "poc_aa_sandbox"},
    )
    return {
        "consent_id": consent_id,
        "case_id": case_id,
        "borrower_id": app.borrower_id,
        "aa_handle": handle,
        "fi_types": fi_types,
        "status": "ACTIVE",
        "mode": "poc_aa_sandbox",
        "approved_at": datetime.now(UTC).isoformat(),
    }


async def fetch_aa_financial_information(
    session: AsyncSession,
    *,
    case_id: str,
    consent_id: str,
    actor_id: str,
) -> dict[str, Any]:
    app = (
        await session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
    ).scalar_one_or_none()
    if not app:
        raise NotFoundError(f"Case '{case_id}' not found.")

    txns = (
        await session.execute(select(BankTransactionORM).where(BankTransactionORM.borrower_id == app.borrower_id))
    ).scalars().all()
    gst = (
        await session.execute(select(GstReturnORM).where(GstReturnORM.borrower_id == app.borrower_id))
    ).scalars().all()
    itr = (
        await session.execute(select(ItrRecordORM).where(ItrRecordORM.borrower_id == app.borrower_id))
    ).scalars().all()
    bureau = (
        await session.execute(select(BureauRecordORM).where(BureauRecordORM.borrower_id == app.borrower_id))
    ).scalar_one_or_none()

    summary = {
        "consent_id": consent_id,
        "case_id": case_id,
        "borrower_id": app.borrower_id,
        "fip_sources_fetched": [
            {"fip": "BANK_DEPOSIT_FIP", "records": len(txns)},
            {"fip": "GSTN_GSTR_FIP", "records": len(gst)},
            {"fip": "ITR_FILING_FIP", "records": len(itr)},
            {"fip": "CREDIT_BUREAU_FIP", "records": 1 if bureau else 0},
        ],
        "mode": "poc_aa_sandbox",
        "fetched_at": datetime.now(UTC).isoformat(),
    }

    await append_audit_event(
        session,
        case_id=case_id,
        borrower_id=app.borrower_id,
        actor_type="SYSTEM",
        actor_id=actor_id,
        action="AA_FIP_DATA_FETCHED",
        entity_ref=consent_id,
        payload=summary,
    )
    return summary
