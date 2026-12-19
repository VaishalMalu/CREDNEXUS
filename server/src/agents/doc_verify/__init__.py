"""Document Verification Agent plugin entry point (`src/agents/doc_verify/`)."""

from __future__ import annotations

from typing import Any

from config.settings import get_platform_settings
from shared.contracts.plugin import AgentPluginSpec

__version__ = "1.0.0"


def _build_router() -> Any:
    from agents.doc_verify.api.routes import router

    return router


def _health() -> dict[str, Any]:
    from agents.doc_verify.validators.fuzzy_matcher import RAPIDFUZZ_AVAILABLE

    settings = get_platform_settings()
    return {
        "agent": "doc_verify",
        "version": __version__,
        "status": "ok",
        "fuzzy_engine": "rapidfuzz" if RAPIDFUZZ_AVAILABLE else "stdlib_difflib",
        "supabase_configured": settings.supabase_configured,
    }


async def run_doc_verify(
    application_id: str,
    *,
    force_reverify: bool = False,
    enable_llm_reasoning: bool | None = None,
    requested_by: str = "workflow",
    repository: Any | None = None,
) -> Any:
    """Run `doc_verify` independently or as a step inside a multi-agent workflow."""
    from agents.doc_verify.api.dependencies import build_repository
    from agents.doc_verify.config import get_default_rules
    from agents.doc_verify.schemas.input import VerifyApplicationRequest
    from agents.doc_verify.services.verification_service import DocumentVerificationService

    settings = get_platform_settings()
    repo = repository or build_repository(settings)
    service = DocumentVerificationService(
        repository=repo,
        settings=settings,
        base_rules=get_default_rules(),
    )
    return await service.verify_application(
        VerifyApplicationRequest(
            application_id=application_id,
            force_reverify=force_reverify,
            enable_llm_reasoning=enable_llm_reasoning,
            requested_by=requested_by,
        )
    )


AGENT_SPEC = AgentPluginSpec(
    name="doc_verify",
    version=__version__,
    description=(
        "Hybrid deterministic + Agno LLM Document Verification Agent for MSME loan underwriting."
    ),
    route_prefix="/agents/doc-verify",
    tags=("doc_verify",),
    depends_on=(),
    build_router=_build_router,
    run=run_doc_verify,
    health=_health,
)

__all__ = ["AGENT_SPEC", "__version__", "run_doc_verify"]
