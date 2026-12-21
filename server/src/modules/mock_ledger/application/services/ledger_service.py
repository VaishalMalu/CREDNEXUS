"""Idempotent Mock Core-Banking Ledger Service.

Only creates final approved sanction entries AFTER an authorized human Credit Officer approval.
Never disburses actual funds.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import ApprovalRecordORM, MockLedgerORM
from crednexus.shared.exceptions import ConflictError, PolicyViolationError


async def post_sanction_to_mock_ledger(
    session: AsyncSession,
    *,
    case_id: str,
    borrower_id: str,
    approval_id: str,
    amount_inr: float,
    idempotency_key: str,
) -> MockLedgerORM:
    """Post a simulated sanction record after verifying human approval and idempotency."""
    existing = (
        await session.execute(
            select(MockLedgerORM).where(MockLedgerORM.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing:
        return existing

    approval = (
        await session.execute(
            select(ApprovalRecordORM).where(
                ApprovalRecordORM.approval_id == approval_id,
                ApprovalRecordORM.case_id == case_id,
            )
        )
    ).scalar_one_or_none()

    if not approval or approval.decision != "APPROVE":
        raise PolicyViolationError(
            "Mock ledger sanction posting requires an authorized human APPROVE record."
        )

    dup_sanction = (
        await session.execute(
            select(MockLedgerORM).where(
                MockLedgerORM.case_id == case_id,
                MockLedgerORM.entry_type == "PROPOSED_SANCTION",
            )
        )
    ).scalar_one_or_none()
    if dup_sanction:
        raise ConflictError(f"Sanction ledger entry already exists for case {case_id}.")

    entry = MockLedgerORM(
        ledger_id=f"LDG_{uuid.uuid4().hex[:10].upper()}",
        case_id=case_id,
        borrower_id=borrower_id,
        entry_date=date.today(),
        entry_type="PROPOSED_SANCTION",
        amount_inr=Decimal(str(round(amount_inr, 2))),
        due_date=date.today(),
        paid_date=None,
        dpd=0,
        status="POSTED_SIMULATED",
        outstanding_principal_inr=Decimal(str(round(amount_inr, 2))),
        approval_id=approval_id,
        idempotency_key=idempotency_key,
    )
    session.add(entry)
    return entry
