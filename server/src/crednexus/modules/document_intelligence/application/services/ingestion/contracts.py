"""Unified output contract for all ingestion branches."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

SourceEngine = Literal["native_text", "docling", "paddleocr"]


@dataclass(slots=True)
class UnifiedPageResult:
    """Normalized per-page output contract across native_text, docling, and paddleocr."""

    doc_id: str
    page: int
    sha256: str
    source_engine: SourceEngine
    confidence: float
    text: str
    table_rows: list[list[str]] = field(default_factory=list)
    bbox: list[list[float]] = field(default_factory=list)
    escalated: bool = False
    escalation_reason: str | None = None
    latency_ms: float = 0.0
    cache_hit: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return the strict unified contract dictionary."""
        return {
            "doc_id": self.doc_id,
            "page": self.page,
            "sha256": self.sha256,
            "source_engine": self.source_engine,
            "confidence": round(float(self.confidence), 4),
            "text": self.text,
            "table_rows": self.table_rows,
            "bbox": self.bbox,
        }

    def to_audit_dict(self) -> dict[str, Any]:
        """Return full telemetry including escalation and latency metadata."""
        return asdict(self)
