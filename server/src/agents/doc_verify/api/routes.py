"""FastAPI APIRouter for the `doc_verify` agent (mounted by `main.py` or standalone)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from agents.doc_verify.api.dependencies import (
    get_rules,
    get_verification_service,
    verify_api_key,
)
from agents.doc_verify.schemas.input import ReviewResolutionRequest, VerifyApplicationRequest
from agents.doc_verify.schemas.output import (
    FinancialAnalysisHandoff,
    HumanReviewItem,
    VerificationResult,
)
from agents.doc_verify.schemas.rules import ValidationRuleSet
from agents.doc_verify.services.verification_service import DocumentVerificationService
from agents.doc_verify.validators.fuzzy_matcher import RAPIDFUZZ_AVAILABLE
from config.settings import PlatformSettings, get_platform_settings
from shared.audit import AuditEvent

router = APIRouter()


@router.get("/health", tags=["doc_verify"])
async def health_check(settings: PlatformSettings = Depends(get_platform_settings)) -> dict:
    return {
        "status": "ok",
        "agent": "doc_verify",
        "supabase_configured": settings.supabase_configured,
        "llm_provider": settings.llm_primary_provider,
        "llm_reasoning_enabled": settings.enable_llm_reasoning,
        "fuzzy_engine": "rapidfuzz" if RAPIDFUZZ_AVAILABLE else "stdlib_difflib",
        "external_gov_apis_enabled": settings.external_auth_enabled,
    }


@router.get(
    "/rules",
    response_model=ValidationRuleSet,
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def get_active_rules(rules: ValidationRuleSet = Depends(get_rules)) -> ValidationRuleSet:
    return rules


@router.post(
    "/verify",
    response_model=VerificationResult,
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def verify_application(
    payload: VerifyApplicationRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    service: DocumentVerificationService = Depends(get_verification_service),
) -> VerificationResult:
    effective_payload = payload
    if idempotency_key_header and not payload.idempotency_key:
        effective_payload = payload.model_copy(
            update={"idempotency_key": idempotency_key_header}
        )
    return await service.verify_application(effective_payload)


@router.get(
    "/applications/{application_id}/results/latest",
    response_model=VerificationResult,
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def get_latest_verification_result(
    application_id: str,
    service: DocumentVerificationService = Depends(get_verification_service),
) -> VerificationResult:
    result = await service.get_latest_result(application_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No verification results found for application '{application_id}'.",
        )
    return result


@router.get(
    "/applications/{application_id}/results",
    response_model=list[VerificationResult],
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def list_verification_results(
    application_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    service: DocumentVerificationService = Depends(get_verification_service),
) -> list[VerificationResult]:
    return await service.list_results(application_id, limit=limit)


@router.get(
    "/applications/{application_id}/handoff",
    response_model=FinancialAnalysisHandoff,
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def get_financial_analysis_handoff(
    application_id: str,
    service: DocumentVerificationService = Depends(get_verification_service),
) -> FinancialAnalysisHandoff:
    result = await service.get_latest_result(application_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"Application '{application_id}' has not been verified yet.",
        )
    return result.handoff_payload


@router.get(
    "/review-queue",
    response_model=list[HumanReviewItem],
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def list_human_review_queue(
    application_id: str | None = Query(default=None),
    status: str = Query(default="PENDING_REVIEW"),
    limit: int = Query(default=100, ge=1, le=500),
    service: DocumentVerificationService = Depends(get_verification_service),
) -> list[HumanReviewItem]:
    return await service.list_review_queue(
        application_id=application_id,
        status=status,
        limit=limit,
    )


@router.post(
    "/review-queue/{review_id}/resolve",
    response_model=HumanReviewItem,
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def resolve_human_review_item(
    review_id: str,
    resolution: ReviewResolutionRequest,
    service: DocumentVerificationService = Depends(get_verification_service),
) -> HumanReviewItem:
    return await service.resolve_review_item(review_id, resolution)


@router.get(
    "/applications/{application_id}/audit-trail",
    response_model=list[AuditEvent],
    tags=["doc_verify"],
    dependencies=[Depends(verify_api_key)],
)
async def list_audit_trail(
    application_id: str,
    service: DocumentVerificationService = Depends(get_verification_service),
) -> list[AuditEvent]:
    return await service.list_audit_events(application_id)
