"""Unified FastAPI application mounting all discovered agents under `src/agents/`."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agents.registry import get_agent_registry
from config.settings import get_platform_settings
from shared.exceptions import CredNexusError
from workflows.underwriting import run_underwriting_workflow

logger = logging.getLogger("crednexus.platform")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_platform_settings()
    registry = get_agent_registry(enabled_only=settings.enabled_agents or None)
    logger.info(
        "Starting %s (env=%s, supabase=%s, agents=%s)",
        settings.app_name,
        settings.app_env,
        settings.supabase_configured,
        registry.names(),
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_platform_settings()
    registry = get_agent_registry(enabled_only=settings.enabled_agents or None)

    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        description="Scalable Agno multi-agent MSME loan underwriting platform.",
        lifespan=lifespan,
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
    async def attach_headers(request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(CredNexusError)
    async def handle_domain_error(_: Request, exc: CredNexusError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled platform error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "error_code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected error occurred.",
            },
        )

    @app.get(f"{settings.api_prefix}/health", tags=["Platform"])
    async def platform_health() -> dict:
        return {
            "status": "ok",
            "service": settings.app_name,
            "environment": settings.app_env,
            "supabase_configured": settings.supabase_configured,
            "registered_agents": registry.names(),
        }

    @app.get(f"{settings.api_prefix}/agents", tags=["Platform"])
    async def list_agents() -> list[dict]:
        return [
            {
                "name": s.name,
                "version": s.version,
                "description": s.description,
                "route_prefix": f"{settings.api_prefix}{s.route_prefix}",
                "depends_on": list(s.depends_on),
                "health": s.health() if s.health else {"status": "unknown"},
            }
            for s in registry.list_specs()
        ]

    @app.post(f"{settings.api_prefix}/workflows/underwriting/{{application_id}}", tags=["Workflows"])
    async def execute_underwriting_workflow(application_id: str) -> dict:
        return await run_underwriting_workflow(application_id, registry=registry)

    # Dynamically mount every discovered agent router
    for spec in registry.list_specs():
        if spec.build_router is not None:
            app.include_router(
                spec.build_router(),
                prefix=f"{settings.api_prefix}{spec.route_prefix}",
            )

    return app


app = create_app()
