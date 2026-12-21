"""Centralized FastAPI routes for the `doc_verify` agent."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from agents.doc_verify import get_default_rules, resolve_review_item, verify_application
from agents.doc_verify.schemas import (
    FinancialAnalysisHandoff,
    HumanReviewItem,
    ReviewResolutionRequest,
    ValidationRuleSet,
    VerificationResult,
    VerifyApplicationRequest,
)
from agents.doc_verify.validators import RAPIDFUZZ_AVAILABLE
from config import PlatformSettings, get_settings
from database.doc_verify_store import InMemoryDocVerifyStore, SupabaseDocVerifyStore
from database.supabase import build_supabase_client
from shared.audit import AuditEvent
from shared.exceptions import AuthenticationError, ConfigurationError

router = APIRouter(prefix="/agents/doc-verify", tags=["doc_verify"])

_store: Any = None


def get_store(settings: PlatformSettings = Depends(get_settings)) -> Any:
    global _store
    if _store is not None:
        return _store
    if settings.supabase_configured:
        _store = SupabaseDocVerifyStore(build_supabase_client(settings))
    elif settings.app_env == "production":
        raise ConfigurationError("Supabase credentials are required in production.")
    else:
        _store = InMemoryDocVerifyStore()
    return _store


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: PlatformSettings = Depends(get_settings),
) -> None:
    if settings.api_key and (not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key)):
        raise AuthenticationError("Invalid or missing X-API-Key header.")


@router.get("/health")
async def health(settings: PlatformSettings = Depends(get_settings)) -> dict:
    return {
        "status": "ok",
        "agent": "doc_verify",
        "supabase_configured": settings.supabase_configured,
        "llm_provider": settings.llm_primary_provider,
        "fuzzy_engine": "rapidfuzz" if RAPIDFUZZ_AVAILABLE else "stdlib_difflib",
        "external_gov_apis_enabled": settings.external_auth_enabled,
    }


@router.get("/rules", response_model=ValidationRuleSet, dependencies=[Depends(require_api_key)])
async def active_rules() -> ValidationRuleSet:
    return get_default_rules()


@router.post("/verify", response_model=VerificationResult, dependencies=[Depends(require_api_key)])
async def verify(
    payload: VerifyApplicationRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    store: Any = Depends(get_store),
    settings: PlatformSettings = Depends(get_settings),
) -> VerificationResult:
    if idempotency_key_header and not payload.idempotency_key:
        payload = payload.model_copy(update={"idempotency_key": idempotency_key_header})
    return await verify_application(payload, store=store, settings=settings)


@router.get(
    "/applications/{application_id}/results/latest",
    response_model=VerificationResult,
    dependencies=[Depends(require_api_key)],
)
async def latest_result(application_id: str, store: Any = Depends(get_store)) -> VerificationResult:
    result = await store.get_latest_result(application_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"No results for '{application_id}'.")
    return result


@router.get(
    "/applications/{application_id}/results",
    response_model=list[VerificationResult],
    dependencies=[Depends(require_api_key)],
)
async def list_results(
    application_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    store: Any = Depends(get_store),
) -> list[VerificationResult]:
    return await store.list_results(application_id, limit=limit)


@router.get(
    "/applications/{application_id}/handoff",
    response_model=FinancialAnalysisHandoff,
    dependencies=[Depends(require_api_key)],
)
async def handoff(application_id: str, store: Any = Depends(get_store)) -> FinancialAnalysisHandoff:
    result = await store.get_latest_result(application_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"'{application_id}' has not been verified.")
    return result.handoff_payload


@router.get("/review-queue", response_model=list[HumanReviewItem], dependencies=[Depends(require_api_key)])
async def review_queue(
    application_id: str | None = Query(default=None),
    status: str = Query(default="PENDING_REVIEW"),
    limit: int = Query(default=100, ge=1, le=500),
    store: Any = Depends(get_store),
) -> list[HumanReviewItem]:
    return await store.list_review_queue(application_id=application_id, status=status, limit=limit)


@router.post(
    "/review-queue/{review_id}/resolve",
    response_model=HumanReviewItem,
    dependencies=[Depends(require_api_key)],
)
async def resolve_review(
    review_id: str,
    resolution: ReviewResolutionRequest,
    store: Any = Depends(get_store),
) -> HumanReviewItem:
    return await resolve_review_item(review_id, resolution, store=store)


@router.get(
    "/applications/{application_id}/audit-trail",
    response_model=list[AuditEvent],
    dependencies=[Depends(require_api_key)],
)
async def audit_trail(application_id: str, store: Any = Depends(get_store)) -> list[AuditEvent]:
    return await store.list_audit_events(application_id)
