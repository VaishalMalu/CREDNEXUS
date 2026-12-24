"""CredNexus Litestar Application Entrypoint."""

from __future__ import annotations

import logging

from litestar import Litestar, Request, Response, get
from litestar.config.cors import CORSConfig
from litestar.di import Provide
from litestar.exceptions import HTTPException
from litestar.openapi import OpenAPIConfig

from api.controllers import (
    A2AController,
    AccountAggregatorController,
    AdminController,
    ApplicationsController,
    AuthController,
    DocumentsController,
    DocVerifyController,
    UnderwritingController,
    VideoController,
    VideoPDController,
    VoiceController,
)
from api.middlewares import SecurityHeadersMiddleware, provide_db_session
from config import get_platform_settings, get_settings
from infrastructure.exceptions import CredNexusError
from scripts.bootstrap_dev import init_dev_database_if_needed

logger = logging.getLogger("crednexus.api")


def _configure_agent_logging() -> None:
    """Ensure orchestrator, specialist agent, and audit INFO logs appear under uvicorn."""
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        )
    for name in ("crednexus", "orchestration", "agents"):
        logging.getLogger(name).setLevel(logging.INFO)


@get("/api/v1/health", tags=["platform"])
async def health_check() -> dict:
    settings = get_settings()
    platform_settings = get_platform_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "database_backend": (
            "sqlite" if settings.database_url.startswith("sqlite") else "postgresql_supabase"
        ),
        "supabase_configured": platform_settings.supabase_configured,
    }


def crednexus_exception_handler(_: Request, exc: CredNexusError) -> Response:
    return Response(
        content={"error_code": exc.error_code, "message": exc.message, "details": exc.details},
        status_code=exc.status_code,
    )


def http_exception_handler(_: Request, exc: HTTPException) -> Response:
    return Response(
        content={"error_code": f"HTTP_{exc.status_code}", "message": exc.detail},
        status_code=exc.status_code,
    )


def unexpected_exception_handler(_: Request, exc: Exception) -> Response:
    logger.exception("Unhandled server error: %s", exc)
    return Response(
        content={"error_code": "INTERNAL_SERVER_ERROR", "message": "Unexpected server error."},
        status_code=500,
    )


def create_app() -> Litestar:
    _configure_agent_logging()
    settings = get_settings()
    return Litestar(
        route_handlers=[
            health_check,
            A2AController,
            AuthController,
            ApplicationsController,
            DocumentsController,
            UnderwritingController,
            VoiceController,
            VideoController,
            VideoPDController,
            AdminController,
            AccountAggregatorController,
            DocVerifyController,
        ],
        dependencies={"db_session": Provide(provide_db_session)},
        middleware=[SecurityHeadersMiddleware],
        exception_handlers={
            CredNexusError: crednexus_exception_handler,
            HTTPException: http_exception_handler,
            Exception: unexpected_exception_handler,
        },
        cors_config=CORSConfig(
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        ),
        openapi_config=OpenAPIConfig(title="CredNexus MSME Underwriting API", version="2.0.0"),
        on_startup=[init_dev_database_if_needed],
        debug=settings.app_debug,
    )


app = create_app()
