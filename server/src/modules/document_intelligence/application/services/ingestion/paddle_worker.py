"""PaddleOCR worker with 150-200 DPI rendering and strict per-page timeout."""

from __future__ import annotations

import concurrent.futures
import os
import tempfile
import threading
from pathlib import Path

from modules.document_intelligence.application.services.ingestion.config import IngestionConfig
from modules.document_intelligence.application.services.ingestion.docling_worker import (
    EnginePageOutput,
)
from modules.document_intelligence.application.services.paddle_ocr_adapter import (
    get_paddle_ocr_adapter,
)

_RAPID_OCR_ENGINE: object | None = None
_RAPID_OCR_INIT_LOCK = threading.Lock()
_RAPID_OCR_RUN_LOCK = threading.Lock()


def _get_rapid_ocr_engine() -> object | None:
    """Lazily initialize and cache a single RapidOCR ONNX engine instance."""
    global _RAPID_OCR_ENGINE
    if _RAPID_OCR_ENGINE is not None:
        return _RAPID_OCR_ENGINE
    with _RAPID_OCR_INIT_LOCK:
        if _RAPID_OCR_ENGINE is not None:
            return _RAPID_OCR_ENGINE
        try:
            from rapidocr import RapidOCR  # type: ignore
        except ImportError:
            return None
        _RAPID_OCR_ENGINE = RapidOCR()
        return _RAPID_OCR_ENGINE


def _render_pdf_page_to_png(file_path: Path, page_number: int, dpi: int, out_dir: Path) -> Path:
    """Render a single PDF page at 150-200 DPI for scanned ID/certificate OCR."""
    import fitz  # PyMuPDF

    with fitz.open(str(file_path)) as doc:
        page = doc[page_number - 1]
        pix = page.get_pixmap(dpi=dpi)
        out_path = out_dir / f"page_{page_number}.png"
        pix.save(str(out_path))
        return out_path


def _run_fast_cpu_ocr(image_path: Path) -> EnginePageOutput | None:
    """Use cached RapidOCR (ONNXRuntime) on CPU for fast scanned ID/certificate OCR."""
    engine = _get_rapid_ocr_engine()
    if engine is None:
        return None
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None

    img = np.array(Image.open(image_path).convert("RGB"))
    with _RAPID_OCR_RUN_LOCK:
        res = engine(img)  # type: ignore[operator]
    lines: list[str] = []
    boxes: list[list[float]] = []
    confs: list[float] = []

    txts = getattr(res, "txts", None)
    scores = getattr(res, "scores", None)
    polys = getattr(res, "boxes", None)
    if txts is None:
        txts = []
    if scores is None:
        scores = []
    if polys is None:
        polys = []
    for idx, txt in enumerate(txts):
        if txt:
            lines.append(str(txt))
            if idx < len(scores) and scores[idx] is not None:
                confs.append(float(scores[idx]))
            if idx < len(polys) and polys[idx] is not None:
                pts = polys[idx]
                xs = [float(p[0]) for p in pts]
                ys = [float(p[1]) for p in pts]
                boxes.append([min(xs), min(ys), max(xs), max(ys)])

    text = "\n".join(lines).strip()
    avg_conf = sum(confs) / len(confs) if confs else (0.85 if text else 0.0)
    return EnginePageOutput(text=text, bbox=boxes, confidence=float(avg_conf))


def _run_surya_ocr(image_path: Path) -> EnginePageOutput | None:
    """Optional SuryaOCR fallback when primary OCR times out or returns empty text."""
    try:
        from PIL import Image
        from surya.model.detection.model import load_model as load_det_model  # type: ignore
        from surya.model.detection.model import load_processor as load_det_processor
        from surya.model.recognition.model import load_model as load_rec_model  # type: ignore
        from surya.model.recognition.processor import load_processor as load_rec_processor  # type: ignore
        from surya.ocr import run_ocr  # type: ignore
    except ImportError:
        return None

    img = Image.open(image_path).convert("RGB")
    det_processor, det_model = load_det_processor(), load_det_model()
    rec_model, rec_processor = load_rec_model(), load_rec_processor()
    preds = run_ocr([img], [["en"]], det_model, det_processor, rec_model, rec_processor)
    if not preds:
        return None
    lines = [line.text for line in preds[0].text_lines if getattr(line, "text", None)]
    confs = [float(line.confidence) for line in preds[0].text_lines if getattr(line, "confidence", None) is not None]
    boxes = [list(map(float, line.bbox)) for line in preds[0].text_lines if getattr(line, "bbox", None)]
    text = "\n".join(lines).strip()
    avg_conf = sum(confs) / len(confs) if confs else (0.85 if text else 0.0)
    return EnginePageOutput(text=text, bbox=boxes, confidence=float(avg_conf))


def run_paddle_page(
    file_path: str | Path,
    page_number: int,
    *,
    config: IngestionConfig | None = None,
) -> EnginePageOutput:
    """Render PDF page at 150-200 DPI (or use image directly) and run OCR with strict timeout."""
    cfg = config or IngestionConfig()
    path = Path(file_path)

    def _execute() -> EnginePageOutput:
        use_fast_cpu = os.getenv("INGESTION_USE_FAST_CPU_OCR", "true").lower() == "true"
        device = os.getenv("PADDLEOCR_VL_DEVICE", "cpu").lower()
        if use_fast_cpu and "gpu" not in device:
            if path.suffix.lower() == ".pdf":
                with tempfile.TemporaryDirectory() as tmp:
                    img_path = _render_pdf_page_to_png(path, page_number, cfg.paddle_render_dpi, Path(tmp))
                    fast_out = _run_fast_cpu_ocr(img_path)
            else:
                fast_out = _run_fast_cpu_ocr(path)
            if fast_out is not None and fast_out.text:
                return fast_out
            if path.suffix.lower() != ".pdf":
                surya_out = _run_surya_ocr(path)
                if surya_out is not None and surya_out.text:
                    return surya_out

        os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(Path(tempfile.gettempdir()) / "crednexus_paddlex"))
        adapter = get_paddle_ocr_adapter()
        if path.suffix.lower() == ".pdf":
            with tempfile.TemporaryDirectory() as tmp:
                img_path = _render_pdf_page_to_png(path, page_number, cfg.paddle_render_dpi, Path(tmp))
                ocr_res = adapter.predict_file(img_path)
        else:
            ocr_res = adapter.predict_file(path)

        if not ocr_res.success or not ocr_res.pages:
            return EnginePageOutput(
                text="",
                confidence=0.0,
                error=ocr_res.error_message or "paddle_ocr_failed",
            )

        page_res = ocr_res.pages[0]
        confs = [b.confidence for b in page_res.blocks if b.confidence is not None]
        avg_conf = sum(confs) / len(confs) if confs else (0.85 if page_res.text.strip() else 0.0)
        boxes = [b.bbox for b in page_res.blocks if b.bbox]
        table_rows: list[list[str]] = []
        for tbl in page_res.tables:
            for row in tbl.get("rows", []):
                table_rows.append([str(c) for c in row])

        return EnginePageOutput(
            text=page_res.text.strip(),
            table_rows=table_rows,
            bbox=boxes,
            confidence=float(avg_conf),
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_execute)
        try:
            return future.result(timeout=cfg.paddle_page_timeout_s)
        except concurrent.futures.TimeoutError:
            if path.suffix.lower() != ".pdf":
                surya_out = _run_surya_ocr(path)
                if surya_out is not None and surya_out.text:
                    return surya_out
            return EnginePageOutput(
                text="",
                confidence=0.0,
                timed_out=True,
                error=f"paddle_page_timeout_after_{cfg.paddle_page_timeout_s}s",
            )
        except Exception as exc:
            return EnginePageOutput(text="", confidence=0.0, error=f"paddle_error:{exc}")
