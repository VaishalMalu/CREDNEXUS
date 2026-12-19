"""Environment-driven configuration for the MSME document ingestion pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IngestionConfig:
    """Configuration for pre-flight, Docling, PaddleOCR, caching, and pools."""

    # Pre-flight native text thresholds
    preflight_min_chars: int = 120
    preflight_min_alnum_ratio: float = 0.45

    # Rendering & timeouts
    paddle_render_dpi: int = 175  # 150-200 DPI for scanned IDs/certs
    paddle_page_timeout_s: float = 12.0
    docling_page_timeout_s: float = 20.0

    # Quality-gated escalation
    confidence_threshold: float = 0.72
    enable_escalation: bool = True

    # Docling configuration (local or Docling Serve)
    docling_serve_url: str | None = None
    docling_model_name: str = "granite-docling-258m"
    docling_disable_ocr_on_native: bool = True

    # Bounded concurrency & caching
    max_workers: int = 4
    cache_dir: str | None = None
    redaction_salt: str = ""

    @classmethod
    def from_env(cls) -> IngestionConfig:
        """Load configuration from environment variables without hardcoded secrets."""
        dpi = int(os.getenv("INGESTION_PADDLE_DPI", "175"))
        dpi = max(150, min(200, dpi))
        return cls(
            preflight_min_chars=int(os.getenv("INGESTION_PREFLIGHT_MIN_CHARS", "120")),
            preflight_min_alnum_ratio=float(os.getenv("INGESTION_PREFLIGHT_MIN_ALNUM_RATIO", "0.45")),
            paddle_render_dpi=dpi,
            paddle_page_timeout_s=float(os.getenv("INGESTION_PADDLE_TIMEOUT_S", "12.0")),
            docling_page_timeout_s=float(os.getenv("INGESTION_DOCLING_TIMEOUT_S", "20.0")),
            confidence_threshold=float(os.getenv("INGESTION_CONFIDENCE_THRESHOLD", "0.72")),
            enable_escalation=os.getenv("INGESTION_ENABLE_ESCALATION", "true").lower() == "true",
            docling_serve_url=os.getenv("DOCLING_SERVE_URL") or None,
            docling_model_name=os.getenv("DOCLING_MODEL_NAME", "granite-docling-258m"),
            docling_disable_ocr_on_native=os.getenv("DOCLING_DISABLE_OCR_ON_NATIVE", "true").lower() == "true",
            max_workers=max(1, int(os.getenv("INGESTION_MAX_WORKERS", "4"))),
            cache_dir=os.getenv("INGESTION_CACHE_DIR") or None,
            redaction_salt=os.getenv("INGESTION_REDACTION_SALT", ""),
        )
