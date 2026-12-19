"""Minimal FastAPI entrypoint mounting centralized agent routers."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import doc_verify_router
from config import get_settings
from shared.exceptions import CredNexusError

logger = logging.getLogger("crednexus.api")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        debug=settings.app_debug,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_and_correlation_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = (
            request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(CredNexusError)
    async def domain_error_handler(_: Request, exc: CredNexusError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error_code": exc.error_code, "message": exc.message, "details": exc.details},
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"error_code": "INTERNAL_SERVER_ERROR", "message": "Unexpected server error."},
        )

    @app.get(f"{settings.api_prefix}/health", tags=["platform"])
    async def health() -> dict:
        return {
            "status": "ok",
            "service": settings.app_name,
            "environment": settings.app_env,
            "supabase_configured": settings.supabase_configured,
        }

    # Mount each agent router here — add future agents with a single line.
    app.include_router(doc_verify_router, prefix=settings.api_prefix)

    return app


app = create_app()
