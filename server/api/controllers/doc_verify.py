"""Litestar Controller for testing and serving the `doc_verify` Agno agent."""

from __future__ import annotations

import hmac
from typing import Any

from litestar import Controller, Request, Response, get, post
from litestar.exceptions import HTTPException, NotAuthorizedException, NotFoundException
from litestar.params import Parameter

from agents.doc_verify import get_default_rules, resolve_review_item, verify_application
from agents.doc_verify.schemas import (
    ReviewResolutionRequest,
    VerifyApplicationRequest,
)
from agents.doc_verify.validators import RAPIDFUZZ_AVAILABLE
from config import PlatformSettings, get_settings
from database.doc_verify_store import InMemoryDocVerifyStore, SupabaseDocVerifyStore
from database.supabase import build_supabase_client
from shared.exceptions import ConfigurationError, CredNexusError

_store: Any = None


def get_doc_verify_store(settings: PlatformSettings | None = None) -> Any:
    global _store
    if _store is not None:
        return _store
    cfg = settings or get_settings()
    if cfg.supabase_configured:
        _store = SupabaseDocVerifyStore(build_supabase_client(cfg))
    elif cfg.app_env == "production":
        raise ConfigurationError("Supabase credentials are required in production.")
    else:
        _store = InMemoryDocVerifyStore()
    return _store


def set_doc_verify_store(store: Any) -> None:
    """Allow tests or startup hooks to inject a specific store (e.g., seeded in-memory)."""
    global _store
    _store = store


def _check_api_key(request: Request, settings: PlatformSettings) -> None:
    if not settings.api_key:
        return
    provided = request.headers.get("X-API-Key")
    if not provided or not hmac.compare_digest(provided, settings.api_key):
        raise NotAuthorizedException(detail="Invalid or missing X-API-Key header.")


class DocVerifyController(Controller):
    """Thin Litestar HTTP adapter delegating directly to `agents.doc_verify`."""

    path = "/api/v1/agents/doc-verify"
    tags = ["doc_verify"]

    @get("/health")
    async def health(self) -> dict[str, Any]:
        settings = get_settings()
        return {
            "status": "ok",
            "framework": "litestar",
            "agent": "doc_verify",
            "supabase_configured": settings.supabase_configured,
            "llm_provider": settings.llm_primary_provider,
            "fuzzy_engine": "rapidfuzz" if RAPIDFUZZ_AVAILABLE else "stdlib_difflib",
            "external_gov_apis_enabled": settings.external_auth_enabled,
        }

    @get("/rules")
    async def active_rules(self, request: Request) -> dict[str, Any]:
        _check_api_key(request, get_settings())
        return get_default_rules().model_dump(mode="json")

    @post("/verify")
    async def verify(
        self,
        request: Request,
        data: VerifyApplicationRequest,
    ) -> dict[str, Any]:
        settings = get_settings()
        _check_api_key(request, settings)
        idem_header = request.headers.get("Idempotency-Key")
        payload = (
            data.model_copy(update={"idempotency_key": idem_header})
            if idem_header and not data.idempotency_key
            else data
        )
        result = await verify_application(
            payload,
            store=get_doc_verify_store(settings),
            settings=settings,
        )
        return result.model_dump(mode="json")

    @get("/applications/{application_id:str}/results/latest")
    async def latest_result(self, request: Request, application_id: str) -> dict[str, Any]:
        settings = get_settings()
        _check_api_key(request, settings)
        result = await get_doc_verify_store(settings).get_latest_result(application_id)
        if result is None:
            raise NotFoundException(detail=f"No verification results for '{application_id}'.")
        return result.model_dump(mode="json")

    @get("/applications/{application_id:str}/results")
    async def list_results(
        self,
        request: Request,
        application_id: str,
        limit: int = Parameter(default=20, ge=1, le=100),
    ) -> list[dict[str, Any]]:
        settings = get_settings()
        _check_api_key(request, settings)
        rows = await get_doc_verify_store(settings).list_results(application_id, limit=limit)
        return [r.model_dump(mode="json") for r in rows]

    @get("/applications/{application_id:str}/handoff")
    async def handoff(self, request: Request, application_id: str) -> dict[str, Any]:
        settings = get_settings()
        _check_api_key(request, settings)
        result = await get_doc_verify_store(settings).get_latest_result(application_id)
        if result is None:
            raise NotFoundException(detail=f"'{application_id}' has not been verified.")
        return result.handoff_payload.model_dump(mode="json")

    @get("/review-queue")
    async def review_queue(
        self,
        request: Request,
        application_id: str | None = Parameter(default=None),
        status: str = Parameter(default="PENDING_REVIEW"),
        limit: int = Parameter(default=100, ge=1, le=500),
    ) -> list[dict[str, Any]]:
        settings = get_settings()
        _check_api_key(request, settings)
        items = await get_doc_verify_store(settings).list_review_queue(
            application_id=application_id,
            status=status,
            limit=limit,
        )
        return [i.model_dump(mode="json") for i in items]

    @post("/review-queue/{review_id:str}/resolve")
    async def resolve_review(
        self,
        request: Request,
        review_id: str,
        data: ReviewResolutionRequest,
    ) -> dict[str, Any]:
        settings = get_settings()
        _check_api_key(request, settings)
        updated = await resolve_review_item(
            review_id,
            data,
            store=get_doc_verify_store(settings),
        )
        return updated.model_dump(mode="json")

    @get("/applications/{application_id:str}/audit-trail")
    async def audit_trail(self, request: Request, application_id: str) -> list[dict[str, Any]]:
        settings = get_settings()
        _check_api_key(request, settings)
        events = await get_doc_verify_store(settings).list_audit_events(application_id)
        return [e.model_dump(mode="json") for e in events]


def crednexus_error_handler(_: Request, exc: CredNexusError) -> Response:
    return Response(
        content={"error_code": exc.error_code, "message": exc.message, "details": exc.details},
        status_code=exc.status_code,
    )


def http_error_handler(_: Request, exc: HTTPException) -> Response:
    return Response(
        content={"error_code": f"HTTP_{exc.status_code}", "message": exc.detail},
        status_code=exc.status_code,
    )
