"""Modular MSME document ingestion pipeline (native_text, Docling, PaddleOCR)."""

from modules.document_intelligence.application.services.ingestion.cache import PageCache
from modules.document_intelligence.application.services.ingestion.config import IngestionConfig
from modules.document_intelligence.application.services.ingestion.contracts import (
    SourceEngine,
    UnifiedPageResult,
)
from modules.document_intelligence.application.services.ingestion.redaction import (
    hash_aadhaar,
    redact_sensitive_ids,
)
from modules.document_intelligence.application.services.ingestion.router import (
    IngestionRouter,
    select_primary_engine,
)

__all__ = [
    "IngestionConfig",
    "IngestionRouter",
    "PageCache",
    "SourceEngine",
    "UnifiedPageResult",
    "hash_aadhaar",
    "redact_sensitive_ids",
    "select_primary_engine",
]
