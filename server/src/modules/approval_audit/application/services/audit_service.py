"""Immutable SHA-256 Hash-Chained Audit Trail Service."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import AuditTrailORM


def _sha256_str(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def append_audit_event(
    session: AsyncSession,
    *,
    case_id: str,
    borrower_id: str,
    actor_type: str,
    actor_id: str,
    action: str,
    entity_ref: str | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditTrailORM:
    """Append an immutable audit event linked via SHA-256 to the case's previous event."""
    stmt = (
        select(AuditTrailORM)
        .where(AuditTrailORM.case_id == case_id)
        .order_by(desc(AuditTrailORM.event_ts))
        .limit(1)
    )
    prev = (await session.execute(stmt)).scalar_one_or_none()
    prev_hash = prev.event_hash if prev else "GENESIS"

    payload_json = json.dumps(payload or {}, sort_keys=True, default=str)
    payload_hash = _sha256_str(payload_json)
    event_id = f"AUD_{uuid.uuid4().hex[:12].upper()}"
    event_ts = datetime.now(UTC)
    event_hash = _sha256_str(f"{prev_hash}|{event_id}|{case_id}|{actor_id}|{action}|{payload_hash}")

    record = AuditTrailORM(
        event_id=event_id,
        case_id=case_id,
        borrower_id=borrower_id,
        event_ts=event_ts,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        entity_ref=entity_ref,
        payload_hash=payload_hash,
        prev_event_hash=prev_hash,
        event_hash=event_hash,
    )
    session.add(record)
    return record
