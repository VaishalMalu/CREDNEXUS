"""Service layer exports for `doc_verify` (lazy to avoid workflow cycle)."""

from __future__ import annotations

from typing import Any

from agents.doc_verify.services.decision_engine import (
    compute_decision,
    evaluate_financial_analysis_readiness,
)
from agents.doc_verify.services.idempotency import compute_idempotency_key

__all__ = [
    "DocumentVerificationService",
    "compute_decision",
    "compute_idempotency_key",
    "evaluate_financial_analysis_readiness",
]


def __getattr__(name: str) -> Any:
    if name == "DocumentVerificationService":
        from agents.doc_verify.services.verification_service import DocumentVerificationService

        return DocumentVerificationService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
