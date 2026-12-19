"""PaddleOCR-VL-1.6 Document Parsing Adapter.

Provides thread-safe, lazy-initialized access to ``PaddleOCRVL(pipeline_version="v1.6")``
with explicit error handling, multipage PDF support, raw output preservation,
and configurable (never silent) fallback.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from crednexus.shared.config import get_settings

logger = logging.getLogger(__name__)

SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"}
SUPPORTED_PDF_EXTENSIONS = {".pdf"}


class OCREngineError(RuntimeError):
    """Base error for OCR engine failures."""


class OCRInitializationError(OCREngineError):
    """Raised when PaddleOCR-VL-1.6 cannot be initialized."""


class OCRInferenceError(OCREngineError):
    """Raised when OCR inference fails on a document."""


@dataclass(slots=True)
class OCRBlock:
    """Normalized layout/text block from a single page."""

    text: str
    block_type: str = "text"
    bbox: list[float] | None = None
    polygon: list[list[float]] | None = None
    confidence: float | None = None


@dataclass(slots=True)
class OCRPageResult:
    """Normalized OCR result for a single document page."""

    page_number: int
    text: str
    blocks: list[OCRBlock] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    raw_output: Any = None
    image_width: int | None = None
    image_height: int | None = None
    low_resolution_warning: bool = False


@dataclass(slots=True)
class OCRDocumentResult:
    """Complete OCR result across all pages of a document."""

    success: bool
    ocr_engine: str
    model_version: str
    processing_time_ms: float
    page_count: int
    pages: list[OCRPageResult] = field(default_factory=list)
    fallback_used: bool = False
    fallback_reason: str | None = None
    error_message: str | None = None


class PaddleOCRVLAdapter:
    """Thread-safe, lazy-loaded adapter around PaddleOCR-VL-1.6."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pipeline: Any = None
        self._init_error: str | None = None
        self._semaphore: threading.Semaphore | None = None

    def _get_semaphore(self) -> threading.Semaphore:
        if self._semaphore is None:
            settings = get_settings()
            self._semaphore = threading.Semaphore(max(1, settings.ocr_max_concurrency))
        return self._semaphore

    def _ensure_initialized(self) -> Any:
        if self._pipeline is not None:
            return self._pipeline
        with self._lock:
            if self._pipeline is not None:
                return self._pipeline
            settings = get_settings()
            try:
                from paddleocr import PaddleOCRVL  # type: ignore

                kwargs: dict[str, Any] = {
                    "pipeline_version": settings.paddleocr_vl_pipeline_version,
                }
                if settings.paddleocr_vl_model_dir:
                    kwargs["model_dir"] = settings.paddleocr_vl_model_dir
                if settings.paddleocr_vl_device:
                    kwargs["device"] = settings.paddleocr_vl_device

                self._pipeline = PaddleOCRVL(**kwargs)
                self._init_error = None
                return self._pipeline
            except MemoryError as exc:
                self._init_error = f"Out of memory initializing PaddleOCR-VL: {exc}"
                raise OCRInitializationError(self._init_error) from exc
            except Exception as exc:
                self._init_error = f"Failed to initialize PaddleOCR-VL-{settings.paddleocr_vl_pipeline_version}: {exc}"
                raise OCRInitializationError(self._init_error) from exc

    def predict_file(self, file_path: str | Path) -> OCRDocumentResult:
        """Run PaddleOCR-VL-1.6 on a PDF or image file.

        Never returns ``success=True`` if inference fails.
        """
        t0 = time.perf_counter()
        settings = get_settings()
        path = Path(file_path)
        ext = path.suffix.lower()

        if not path.exists() or not path.is_file():
            return OCRDocumentResult(
                success=False,
                ocr_engine=settings.ocr_primary_engine,
                model_version=settings.paddleocr_vl_pipeline_version,
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=0,
                error_message=f"File not found: {path.name}",
            )

        if ext not in SUPPORTED_IMAGE_EXTENSIONS and ext not in SUPPORTED_PDF_EXTENSIONS:
            return OCRDocumentResult(
                success=False,
                ocr_engine=settings.ocr_primary_engine,
                model_version=settings.paddleocr_vl_pipeline_version,
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=0,
                error_message=f"Unsupported file extension '{ext}' for OCR.",
            )

        sem = self._get_semaphore()
        acquired = sem.acquire(timeout=settings.ocr_request_timeout_seconds)
        if not acquired:
            return OCRDocumentResult(
                success=False,
                ocr_engine=settings.ocr_primary_engine,
                model_version=settings.paddleocr_vl_pipeline_version,
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=0,
                error_message="OCR concurrency timeout exceeded.",
            )

        try:
            if ext in SUPPORTED_PDF_EXTENSIONS:
                import pymupdf  # type: ignore

                with pymupdf.open(path) as doc:
                    if doc.page_count > 0 and doc.page_count <= settings.ocr_max_pages:
                        digital_pages = [
                            OCRPageResult(
                                page_number=idx,
                                text=(p.get_text("text") or "").strip(),
                                blocks=[OCRBlock(text=(p.get_text("text") or "").strip(), block_type="text", confidence=1.0)],
                            )
                            for idx, p in enumerate(doc, start=1)
                        ]
                        if all(len(dp.text) >= 40 for dp in digital_pages):
                            return OCRDocumentResult(
                                success=True,
                                ocr_engine="pymupdf_text_layer",
                                model_version=settings.paddleocr_vl_pipeline_version,
                                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                                page_count=len(digital_pages),
                                pages=digital_pages,
                            )

            pipeline = self._ensure_initialized()
            if ext in SUPPORTED_PDF_EXTENSIONS:
                pages = self._predict_pdf(pipeline, path, settings)
            else:
                pages = [self._predict_image(pipeline, path, page_number=1, settings=settings)]

            return OCRDocumentResult(
                success=True,
                ocr_engine="paddleocr_vl",
                model_version=settings.paddleocr_vl_pipeline_version,
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=len(pages),
                pages=pages,
            )
        except (OCRInitializationError, OCRInferenceError, MemoryError, OSError) as exc:
            logger.warning("PaddleOCR-VL failed for %s: %s", path.name, exc)
            if settings.ocr_fallback_engine == "pymupdf_tesseract":
                return self._run_explicit_fallback(path, reason=str(exc), t0=t0)
            return OCRDocumentResult(
                success=False,
                ocr_engine="paddleocr_vl",
                model_version=settings.paddleocr_vl_pipeline_version,
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=0,
                error_message=str(exc),
            )
        except Exception as exc:
            logger.exception("Unexpected OCR failure for %s", path.name)
            return OCRDocumentResult(
                success=False,
                ocr_engine="paddleocr_vl",
                model_version=settings.paddleocr_vl_pipeline_version,
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=0,
                error_message=f"Unexpected OCR error: {exc}",
            )
        finally:
            sem.release()

    def _predict_image(
        self,
        pipeline: Any,
        image_path: Path,
        *,
        page_number: int,
        settings: Any,
    ) -> OCRPageResult:
        width: int | None = None
        height: int | None = None
        low_res = False
        infer_path = image_path
        tmp_resized: Path | None = None
        try:
            with Image.open(image_path) as img:
                width, height = img.size
                if width < settings.ocr_min_image_width or height < settings.ocr_min_image_height:
                    low_res = True
                # Downscale oversized phone photos (>1024px) to prevent CPU OOM
                if max(width, height) > 1024:
                    resized = img.convert("RGB")
                    resized.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
                    fd, tmp_name = tempfile.mkstemp(suffix=".jpg", prefix="crednexus_resized_")
                    os.close(fd)
                    tmp_resized = Path(tmp_name)
                    resized.save(tmp_resized, format="JPEG", quality=85)
                    infer_path = tmp_resized
        except Exception as exc:
            raise OCRInferenceError(f"Corrupted or unreadable image on page {page_number}: {exc}") from exc

        try:
            raw_output = pipeline.predict(str(infer_path))
        except MemoryError as exc:
            raise OCRInferenceError(f"Out of memory during inference on page {page_number}: {exc}") from exc
        except Exception as exc:
            raise OCRInferenceError(f"PaddleOCR-VL inference failed on page {page_number}: {exc}") from exc
        finally:
            if tmp_resized is not None:
                try:
                    tmp_resized.unlink(missing_ok=True)
                except OSError:
                    pass

        return self._normalize_page_output(
            raw_output=raw_output,
            page_number=page_number,
            width=width,
            height=height,
            low_res=low_res,
        )

    def _predict_pdf(self, pipeline: Any, pdf_path: Path, settings: Any) -> list[OCRPageResult]:
        try:
            import pymupdf  # type: ignore
        except Exception as exc:
            raise OCRInferenceError(f"PyMuPDF required for PDF page handling: {exc}") from exc

        pages: list[OCRPageResult] = []
        tmp_files: list[Path] = []
        try:
            with pymupdf.open(pdf_path) as doc:
                if doc.page_count == 0:
                    raise OCRInferenceError("PDF has 0 pages.")
                if doc.page_count > settings.ocr_max_pages:
                    raise OCRInferenceError(
                        f"PDF page count ({doc.page_count}) exceeds limit ({settings.ocr_max_pages})."
                    )
                for idx, page in enumerate(doc, start=1):
                    digital_txt = (page.get_text("text") or "").strip()
                    if len(digital_txt) >= 40:
                        pages.append(
                            OCRPageResult(
                                page_number=idx,
                                text=digital_txt,
                                blocks=[OCRBlock(text=digital_txt, block_type="text", confidence=1.0)],
                            )
                        )
                        continue
                    pix = page.get_pixmap(dpi=120)
                    fd, tmp_name = tempfile.mkstemp(suffix=f"_p{idx}.png", prefix="crednexus_ocr_")
                    os.close(fd)
                    tmp_path = Path(tmp_name)
                    tmp_files.append(tmp_path)
                    pix.save(str(tmp_path))
                    page_res = self._predict_image(pipeline, tmp_path, page_number=idx, settings=settings)
                    pages.append(page_res)
        except OCRInferenceError:
            raise
        except Exception as exc:
            raise OCRInferenceError(f"Corrupted or unreadable PDF: {exc}") from exc
        finally:
            for tmp in tmp_files:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
        return pages

    @staticmethod
    def _normalize_page_output(
        *,
        raw_output: Any,
        page_number: int,
        width: int | None,
        height: int | None,
        low_res: bool,
    ) -> OCRPageResult:
        """Normalize PaddleOCR-VL predict() output without inventing fields."""
        blocks: list[OCRBlock] = []
        tables: list[dict[str, Any]] = []
        text_parts: list[str] = []

        items = list(raw_output) if isinstance(raw_output, (list, tuple)) else [raw_output]
        for item in items:
            if item is None:
                continue
            # PaddleOCRVL result objects may expose .json, .markdown, or dict-like keys
            data: dict[str, Any] | None = None
            if isinstance(item, dict):
                data = item
            elif hasattr(item, "json") and isinstance(item.json, dict):
                data = item.json
            elif hasattr(item, "res") and isinstance(item.res, dict):
                data = item.res

            if data is not None:
                parsing_res = data.get("parsing_res_list") or data.get("blocks") or []
                if isinstance(parsing_res, list) and parsing_res:
                    for blk in parsing_res:
                        if not isinstance(blk, dict):
                            continue
                        content = str(blk.get("block_content") or blk.get("text") or "").strip()
                        label = str(blk.get("block_label") or blk.get("type") or "text")
                        bbox = blk.get("block_bbox") or blk.get("bbox")
                        conf = blk.get("confidence") or blk.get("score")
                        conf_val = float(conf) if isinstance(conf, (int, float)) else None
                        if content:
                            text_parts.append(content)
                            blocks.append(
                                OCRBlock(
                                    text=content,
                                    block_type=label,
                                    bbox=list(bbox) if isinstance(bbox, (list, tuple)) else None,
                                    confidence=conf_val,
                                )
                            )
                        if label.lower() == "table":
                            tables.append({"content": content, "bbox": bbox, "page_number": page_number})
                elif "rec_texts" in data and isinstance(data["rec_texts"], list):
                    scores = data.get("rec_scores") or []
                    polys = data.get("dt_polys") or []
                    for i, txt in enumerate(data["rec_texts"]):
                        s = str(txt).strip()
                        if not s:
                            continue
                        text_parts.append(s)
                        conf_val = float(scores[i]) if i < len(scores) and isinstance(scores[i], (int, float)) else None
                        poly = polys[i].tolist() if i < len(polys) and hasattr(polys[i], "tolist") else None
                        blocks.append(OCRBlock(text=s, block_type="text", polygon=poly, confidence=conf_val))
            elif hasattr(item, "markdown") and isinstance(item.markdown, dict):
                md_text = str(item.markdown.get("markdown_texts") or "").strip()
                if md_text:
                    text_parts.append(md_text)
                    blocks.append(OCRBlock(text=md_text, block_type="markdown", confidence=None))
            else:
                s = str(item).strip()
                if s:
                    text_parts.append(s)
                    blocks.append(OCRBlock(text=s, block_type="text", confidence=None))

        return OCRPageResult(
            page_number=page_number,
            text="\n".join(text_parts),
            blocks=blocks,
            tables=tables,
            raw_output=raw_output if isinstance(raw_output, (dict, list, str)) else str(raw_output),
            image_width=width,
            image_height=height,
            low_resolution_warning=low_res,
        )

    @staticmethod
    def _run_explicit_fallback(path: Path, *, reason: str, t0: float) -> OCRDocumentResult:
        """Explicit, non-silent fallback to PyMuPDF + Tesseract when configured."""
        ext = path.suffix.lower()
        pages: list[OCRPageResult] = []
        try:
            if ext == ".pdf":
                import pymupdf  # type: ignore

                with pymupdf.open(path) as doc:
                    for idx, page in enumerate(doc, start=1):
                        txt = (page.get_text("text") or "").strip()
                        pages.append(OCRPageResult(page_number=idx, text=txt))
            else:
                import pytesseract  # type: ignore

                with Image.open(path) as img:
                    txt = pytesseract.image_to_string(img)
                    pages.append(
                        OCRPageResult(
                            page_number=1,
                            text=txt,
                            image_width=img.width,
                            image_height=img.height,
                        )
                    )
            return OCRDocumentResult(
                success=True,
                ocr_engine="pymupdf_tesseract",
                model_version="fallback",
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=len(pages),
                pages=pages,
                fallback_used=True,
                fallback_reason=reason,
            )
        except Exception as exc:
            return OCRDocumentResult(
                success=False,
                ocr_engine="pymupdf_tesseract",
                model_version="fallback",
                processing_time_ms=round((time.perf_counter() - t0) * 1000, 2),
                page_count=0,
                fallback_used=True,
                fallback_reason=reason,
                error_message=f"Fallback OCR also failed: {exc}",
            )


_adapter_instance: PaddleOCRVLAdapter | None = None


def get_paddle_ocr_adapter() -> PaddleOCRVLAdapter:
    """Return the shared singleton PaddleOCRVLAdapter."""
    global _adapter_instance
    if _adapter_instance is None:
        _adapter_instance = PaddleOCRVLAdapter()
    return _adapter_instance
