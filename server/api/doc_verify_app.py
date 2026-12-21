"""Standalone Litestar app for testing `doc_verify` independently of legacy controllers.

Run with:
    cd server
    uv run uvicorn api.doc_verify_app:app --port 8000 --reload

OpenAPI / Swagger UI:
    http://127.0.0.1:8000/schema/swagger
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

# Ensure `server/src` is importable without shadowing `server/api`.
_SERVER_DIR = Path(__file__).resolve().parents[1]
_SRC_DIR = str(_SERVER_DIR / "src")
if _SRC_DIR not in sys.path:
    sys.path.append(_SRC_DIR)

from litestar import Litestar, get  # noqa: E402
from litestar.config.cors import CORSConfig  # noqa: E402
from litestar.openapi import OpenAPIConfig  # noqa: E402

from config import get_settings  # noqa: E402
from shared.exceptions import CredNexusError  # noqa: E402


def _load_doc_verify_controller():
    """Load `api/controllers/doc_verify.py` without triggering legacy `controllers/__init__.py`."""
    ctrl_path = _SERVER_DIR / "api" / "controllers" / "doc_verify.py"
    spec = importlib.util.spec_from_file_location("crednexus_doc_verify_controller", ctrl_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["crednexus_doc_verify_controller"] = mod
    spec.loader.exec_module(mod)
    return mod


_ctrl_mod = _load_doc_verify_controller()
DocVerifyController = _ctrl_mod.DocVerifyController
crednexus_error_handler = _ctrl_mod.crednexus_error_handler


@get("/api/v1/health", tags=["platform"])
async def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "framework": "litestar",
        "service": settings.app_name,
        "environment": settings.app_env,
        "supabase_configured": settings.supabase_configured,
    }


def create_app() -> Litestar:
    settings = get_settings()
    return Litestar(
        route_handlers=[health_check, DocVerifyController],
        exception_handlers={CredNexusError: crednexus_error_handler},
        cors_config=CORSConfig(
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        ),
        openapi_config=OpenAPIConfig(
            title="CredNexus Document Verification API (Litestar)",
            version="1.0.0",
        ),
        debug=settings.app_debug,
    )


app = create_app()
