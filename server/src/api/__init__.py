"""Centralized FastAPI routers (add one file + include_router per new agent)."""

from api.doc_verify import router as doc_verify_router

__all__ = ["doc_verify_router"]
