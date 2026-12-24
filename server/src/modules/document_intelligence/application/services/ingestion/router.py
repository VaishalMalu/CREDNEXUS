"""Job-based page router with pre-flight fast-path, quality-gated escalation, and bounded pool."""

from __future__ import annotations

import concurrent.futures
import hashlib
import logging
import time
from pathlib import Path
from typing import Callable

from modules.document_intelligence.application.services.ingestion.cache import PageCache
from modules.document_intelligence.application.services.ingestion.config import IngestionConfig
from modules.document_intelligence.application.services.ingestion.contracts import (
    SourceEngine,
    UnifiedPageResult,
)
from modules.document_intelligence.application.services.ingestion.docling_worker import (
    EnginePageOutput,
    run_docling_page,
)
from modules.document_intelligence.application.services.ingestion.paddle_worker import (
    run_paddle_page,
)
from modules.document_intelligence.application.services.ingestion.preflight import (
    PreflightResult,
    extract_native_page,
)
from modules.document_intelligence.application.services.ingestion.redaction import (
    redact_sensitive_ids,
)

logger = logging.getLogger(__name__)

DOCLING_JOB_TYPES = frozenset({
    "GST_RETURN",
    "GSTR-1",
    "GSTR-3B",
    "GSTR-2B",
    "PROFIT_AND_LOSS",
    "BALANCE_SHEET",
    "FINANCIAL_STATEMENT",
    "ITR",
    "BANK_STATEMENT",
})

PADDLE_JOB_TYPES = frozenset({
    "PAN",
    "AADHAAR",
    "UDYAM_CERT",
    "GST_REGISTRATION",
    "BUSINESS_REGISTRATION",
    "RECEIPT",
    "PHOTO",
})

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"})


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def select_primary_engine(doc_type: str, file_path: str | Path) -> SourceEngine:
    """Route table-heavy/multi-column jobs to Docling and scanned IDs/photos to PaddleOCR."""
    ext = Path(file_path).suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return "paddleocr"
    normalized = doc_type.strip().upper()
    if normalized in DOCLING_JOB_TYPES:
        return "docling"
    if normalized in PADDLE_JOB_TYPES:
        return "paddleocr"
    return "docling" if ext == ".pdf" else "paddleocr"


class IngestionRouter:
    """Orchestrates pre-flight, job-split routing, quality-gated escalation, and caching."""

    def __init__(
        self,
        config: IngestionConfig | None = None,
        cache: PageCache | None = None,
        preflight_fn: Callable[..., PreflightResult] = extract_native_page,
        docling_fn: Callable[..., EnginePageOutput] = run_docling_page,
        paddle_fn: Callable[..., EnginePageOutput] = run_paddle_page,
    ) -> None:
        self.config = config or IngestionConfig.from_env()
        self.cache = cache or PageCache(self.config.cache_dir)
        self._preflight_fn = preflight_fn
        self._docling_fn = docling_fn
        self._paddle_fn = paddle_fn

    def process_page(
        self,
        *,
        file_path: str | Path,
        doc_id: str,
        doc_type: str,
        page_number: int,
        file_sha256: str | None = None,
    ) -> UnifiedPageResult:
        """Process a single page through cache -> pre-flight -> job engine -> optional escalation."""
        t0 = time.perf_counter()
        path = Path(file_path)
        sha256 = file_sha256 or (compute_file_sha256(path) if path.exists() else hashlib.sha256(doc_id.encode()).hexdigest())

        cached = self.cache.get(sha256, page_number)
        if cached is not None:
            cached.doc_id = doc_id
            cached.latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return cached

        # 1. Pre-flight native text / vector table fast-path
        pre = self._preflight_fn(path, page_number, config=self.config)
        if pre.passed:
            result = UnifiedPageResult(
                doc_id=doc_id,
                page=page_number,
                sha256=sha256,
                source_engine="native_text",
                confidence=pre.confidence,
                text=pre.text,
                table_rows=pre.table_rows,
                bbox=pre.bbox,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )
            cached_copy = UnifiedPageResult(
                doc_id=doc_id,
                page=page_number,
                sha256=sha256,
                source_engine="native_text",
                confidence=pre.confidence,
                text=redact_sensitive_ids(pre.text, salt=self.config.redaction_salt),
                table_rows=pre.table_rows,
                bbox=pre.bbox,
                latency_ms=result.latency_ms,
            )
            self.cache.put(cached_copy)
            return result

        # 2. Job-based routing (no whole-file primary+timeout chaining)
        primary: SourceEngine = select_primary_engine(doc_type, path)
        secondary: SourceEngine = "paddleocr" if primary == "docling" else "docling"

        primary_out = self._run_engine(primary, path, page_number)
        chosen_engine: SourceEngine = primary
        chosen_out = primary_out
        escalated = False
        escalation_reason: str | None = None

        # 3. Quality-gated single-page escalation
        needs_escalation = (
            self.config.enable_escalation
            and (
                primary_out.timed_out
                or primary_out.error is not None
                or primary_out.confidence < self.config.confidence_threshold
            )
        )
        if needs_escalation:
            escalation_reason = (
                "timeout"
                if primary_out.timed_out
                else (primary_out.error or f"low_confidence:{primary_out.confidence:.2f}")
            )
            secondary_out = self._run_engine(secondary, path, page_number)
            escalated = True
            if secondary_out.confidence > primary_out.confidence or (not primary_out.text and secondary_out.text):
                chosen_engine = secondary
                chosen_out = secondary_out

        # Fallback: recover rich embedded PDF text when external OCR engines are unavailable.
        if (
            not chosen_out.text.strip()
            and pre.reason == "malformed_vector_tables"
            and len(pre.text.strip()) >= self.config.preflight_min_chars
        ):
            chosen_engine = "native_text"
            chosen_out = EnginePageOutput(
                text=pre.text,
                table_rows=pre.table_rows,
                bbox=pre.bbox,
                confidence=max(pre.confidence, 0.82),
            )
            escalated = True
            escalation_reason = escalation_reason or "fallback_to_native_text"

        result = UnifiedPageResult(
            doc_id=doc_id,
            page=page_number,
            sha256=sha256,
            source_engine=chosen_engine,
            confidence=chosen_out.confidence,
            text=chosen_out.text,
            table_rows=chosen_out.table_rows,
            bbox=chosen_out.bbox,
            escalated=escalated,
            escalation_reason=escalation_reason,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
        cached_copy = UnifiedPageResult(
            doc_id=doc_id,
            page=page_number,
            sha256=sha256,
            source_engine=chosen_engine,
            confidence=chosen_out.confidence,
            text=redact_sensitive_ids(chosen_out.text, salt=self.config.redaction_salt),
            table_rows=chosen_out.table_rows,
            bbox=chosen_out.bbox,
            escalated=escalated,
            escalation_reason=escalation_reason,
            latency_ms=result.latency_ms,
        )
        self.cache.put(cached_copy)
        logger.debug(
            "ingested doc_id=%s page=%d engine=%s conf=%.2f escalated=%s",
            doc_id,
            page_number,
            chosen_engine,
            chosen_out.confidence,
            escalated,
        )
        return result

    def _run_engine(self, engine: SourceEngine, path: Path, page_number: int) -> EnginePageOutput:
        if engine == "docling":
            return self._docling_fn(path, page_number, config=self.config)
        return self._paddle_fn(path, page_number, config=self.config)

    def process_document(
        self,
        *,
        file_path: str | Path,
        doc_id: str,
        doc_type: str,
        page_numbers: list[int],
    ) -> list[UnifiedPageResult]:
        """Process multiple pages concurrently using a bounded ThreadPoolExecutor."""
        path = Path(file_path)
        sha256 = compute_file_sha256(path) if path.exists() else hashlib.sha256(doc_id.encode()).hexdigest()

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
            futures = {
                pool.submit(
                    self.process_page,
                    file_path=path,
                    doc_id=doc_id,
                    doc_type=doc_type,
                    page_number=p,
                    file_sha256=sha256,
                ): p
                for p in page_numbers
            }
            results: list[UnifiedPageResult] = []
            for fut in concurrent.futures.as_completed(futures):
                results.append(fut.result())

        results.sort(key=lambda r: r.page)
        return results
