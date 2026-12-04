"""DigiLocker Consent & Verified Document Pull Adapter (POC Sandbox).

In production, this integrates with the NeGD DigiLocker OAuth2 + Pull APIs.
In the POC, it enforces explicit borrower consent and retrieves verified
KYC (PAN/Aadhaar masked), Udyam Registration, and GST metadata from the database.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    KycRecordORM,
    LoanApplicationORM,
    UdyamRecordORM,
)
from crednexus.modules.approval_audit.application.services.audit_service import append_audit_event
from crednexus.shared.exceptions import NotFoundError, ValidationError


async def fetch_digilocker_documents(
    session: AsyncSession,
    *,
    case_id: str,
    actor_id: str,
    consent_approved: bool,
) -> dict[str, Any]:
    if not consent_approved:
        raise ValidationError("Explicit borrower consent is required for DigiLocker pull.")

    app = (
        await session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
    ).scalar_one_or_none()
    if not app:
        raise NotFoundError(f"Case '{case_id}' not found.")

    kyc = (
        await session.execute(select(KycRecordORM).where(KycRecordORM.borrower_id == app.borrower_id))
    ).scalar_one_or_none()
    udyam = (
        await session.execute(select(UdyamRecordORM).where(UdyamRecordORM.borrower_id == app.borrower_id))
    ).scalar_one_or_none()

    pull_id = f"DGL_{uuid.uuid4().hex[:10].upper()}"
    pulled_docs: list[dict[str, Any]] = []
    if kyc:
        pulled_docs.append(
            {
                "issuer": "Income Tax Department / UIDAI (DigiLocker Sandbox)",
                "doc_type": "KYC_PAN_AADHAAR",
                "pan_masked": kyc.pan_masked,
                "aadhaar_masked": kyc.aadhaar_masked,
                "verification_status": kyc.kyc_overall_status,
            }
        )
    if udyam:
        pulled_docs.append(
            {
                "issuer": "Ministry of MSME (DigiLocker Sandbox)",
                "doc_type": "UDYAM_CERT",
                "udyam_number": udyam.udyam_number,
                "category": udyam.category_declared,
                "registration_status": udyam.registration_status,
            }
        )

    await append_audit_event(
        session,
        case_id=case_id,
        borrower_id=app.borrower_id,
        actor_type="BORROWER",
        actor_id=actor_id,
        action="DIGILOCKER_VERIFIED_FETCH",
        entity_ref=pull_id,
        payload={"pulled_count": len(pulled_docs), "mode": "poc_digilocker_sandbox"},
    )
    return {
        "pull_id": pull_id,
        "case_id": case_id,
        "borrower_id": app.borrower_id,
        "pulled_documents": pulled_docs,
        "mode": "poc_digilocker_sandbox",
        "fetched_at": datetime.now(UTC).isoformat(),
    }
