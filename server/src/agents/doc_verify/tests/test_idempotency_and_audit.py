"""Tests for idempotency replay, force re-verify, audit hash chain, and HITL resolution."""

from __future__ import annotations

import pytest

from agents.doc_verify.repositories.memory_repo import InMemoryVerificationRepository
from agents.doc_verify.schemas.input import (
    ApplicationContext,
    ReviewResolutionRequest,
    VerifyApplicationRequest,
)
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.services.verification_service import DocumentVerificationService
from config.settings import PlatformSettings
from shared.audit import verify_audit_chain


@pytest.mark.asyncio
async def test_idempotency_replay_and_audit_chain(
    clean_application: ApplicationContext,
    rules: ValidationRuleSet,
    settings: PlatformSettings,
):
    repo = InMemoryVerificationRepository({clean_application.application_id: clean_application})
    svc = DocumentVerificationService(repository=repo, settings=settings, base_rules=rules)

    first = await svc.verify_application(
        VerifyApplicationRequest(application_id=clean_application.application_id)
    )
    assert first.idempotent_replay is False

    second = await svc.verify_application(
        VerifyApplicationRequest(application_id=clean_application.application_id)
    )
    assert second.idempotent_replay is True
    assert second.verification_id == first.verification_id

    forced = await svc.verify_application(
        VerifyApplicationRequest(
            application_id=clean_application.application_id,
            force_reverify=True,
        )
    )
    assert forced.idempotent_replay is False
    assert forced.verification_id != first.verification_id

    events = await svc.list_audit_events(clean_application.application_id)
    assert len(events) >= 5
    assert verify_audit_chain(events) is True

    # Tampering breaks hash chain verification
    tampered = list(events)
    tampered[0] = tampered[0].model_copy(update={"payload_hash": "0" * 64})
    assert verify_audit_chain(tampered) is False


@pytest.mark.asyncio
async def test_human_review_queue_resolution(
    clean_application: ApplicationContext,
    rules: ValidationRuleSet,
    settings: PlatformSettings,
):
    ctx = clean_application.model_copy(deep=True)
    ctx.documents[0].extracted_fields[0].confidence = 0.62  # low OCR confidence -> HITL item
    repo = InMemoryVerificationRepository({ctx.application_id: ctx})
    svc = DocumentVerificationService(repository=repo, settings=settings, base_rules=rules)

    res = await svc.verify_application(VerifyApplicationRequest(application_id=ctx.application_id))
    assert res.human_review_items
    assert res.decision.value == "MANUAL_REVIEW"

    pending = await svc.list_review_queue(application_id=ctx.application_id)
    assert len(pending) >= 1

    resolved = await svc.resolve_review_item(
        pending[0].review_id,
        ReviewResolutionRequest(
            review_status="APPROVED",
            reviewer_id="officer_42",
            reviewer_notes="Manually matched PAN image with card header.",
            resolved_value="AABCP1234F",
        ),
    )
    assert resolved.review_status == "APPROVED"
    assert resolved.reviewer_id == "officer_42"

    events = await svc.list_audit_events(ctx.application_id)
    assert any(e.action == "HUMAN_REVIEW_RESOLVED" for e in events)
    assert verify_audit_chain(events) is True
