"""CredNexus Litestar Application Entrypoint."""

from __future__ import annotations

from litestar import Litestar, Request, Response, get
from litestar.config.cors import CORSConfig
from litestar.di import Provide
from litestar.openapi import OpenAPIConfig

from crednexus.shared.config import get_settings
from crednexus.shared.exceptions import CredNexusError

from .bootstrap_dev import init_dev_database_if_needed
from .dependencies import provide_db_session
from .routes_aa_realtime import AccountAggregatorController
from .routes_auth import AuthController
from .routes_cases import ApplicationsController, DocumentsController
from .routes_underwriting import UnderwritingController
from .routes_verification_admin import AdminController, VideoController, VoiceController


@get("/api/v1/health")
async def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql_supabase",
    }


def crednexus_exception_handler(_: Request, exc: CredNexusError) -> Response:
    return Response(
        content={"error_code": exc.error_code, "message": exc.message, "details": exc.details},
        status_code=exc.status_code,
    )


def create_app() -> Litestar:
    settings = get_settings()
    return Litestar(
        route_handlers=[
            health_check,
            AuthController,
            ApplicationsController,
            DocumentsController,
            UnderwritingController,
            VoiceController,
            VideoController,
            AdminController,
            AccountAggregatorController,
        ],
        dependencies={"db_session": Provide(provide_db_session)},
        exception_handlers={CredNexusError: crednexus_exception_handler},
        cors_config=CORSConfig(allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"]),
        openapi_config=OpenAPIConfig(title="CredNexus MSME Underwriting API", version="2.0.0"),
        on_startup=[init_dev_database_if_needed],
        debug=settings.app_debug,
    )


app = create_app()
