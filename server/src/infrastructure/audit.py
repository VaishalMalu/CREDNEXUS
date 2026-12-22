"""Tamper-evident hash-chained audit logging & canonical JSON hashing shared across agents."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from infrastructure.security.pii_masker import mask_pii

logger = logging.getLogger("crednexus.audit")


def compute_snapshot_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 fingerprint of a JSON-serializable payload."""
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditEvent(BaseModel):
    """Hash-chained audit record compatible with CredNexus audit tables."""

    event_id: str
    verification_id: str | None = None
    application_id: str
    borrower_id: str | None = None
    event_ts: datetime = Field(default_factory=lambda: datetime.now(UTC))
    actor_type: str
    actor_id: str
    action: str
    entity_ref: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    payload_hash: str
    prev_event_hash: str | None = None
    event_hash: str


def build_audit_event(
    *,
    application_id: str,
    action: str,
    actor_type: str = "AGENT",
    actor_id: str = "system",
    verification_id: str | None = None,
    borrower_id: str | None = None,
    entity_ref: str | None = None,
    details: dict[str, Any] | None = None,
    prev_event_hash: str | None = None,
) -> AuditEvent:
    """Create a PII-masked, hash-chained AuditEvent and emit structured JSON log."""
    safe_details = json.loads(mask_pii(json.dumps(details or {}, default=str)))
    event_ts = datetime.now(UTC)
    payload_hash = compute_snapshot_hash(
        {
            "application_id": application_id,
            "verification_id": verification_id,
            "action": action,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "entity_ref": entity_ref,
            "details": safe_details,
            "event_ts": event_ts.isoformat(),
        }
    )
    event_hash = hashlib.sha256(
        f"{prev_event_hash or 'GENESIS'}:{payload_hash}".encode("utf-8")
    ).hexdigest()

    event = AuditEvent(
        event_id=f"AUD_{uuid.uuid4().hex[:12].upper()}",
        verification_id=verification_id,
        application_id=application_id,
        borrower_id=borrower_id,
        event_ts=event_ts,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        entity_ref=entity_ref,
        details=safe_details,
        payload_hash=payload_hash,
        prev_event_hash=prev_event_hash,
        event_hash=event_hash,
    )
    logger.info(
        json.dumps(
            {
                "event_id": event.event_id,
                "action": event.action,
                "application_id": event.application_id,
                "verification_id": event.verification_id,
                "actor_id": event.actor_id,
                "event_hash": event.event_hash,
            }
        )
    )
    return event


def verify_audit_chain(events: list[AuditEvent]) -> bool:
    """Verify integrity of an ordered list of hash-chained audit events."""
    prev: str | None = None
    for event in events:
        if event.prev_event_hash != prev:
            return False
        expected = hashlib.sha256(
            f"{prev or 'GENESIS'}:{event.payload_hash}".encode("utf-8")
        ).hexdigest()
        if event.event_hash != expected:
            return False
        prev = event.event_hash
    return True
