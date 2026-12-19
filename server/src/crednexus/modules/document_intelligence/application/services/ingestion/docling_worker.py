"""Docling worker for table-heavy and multi-column MSME financial pages."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from crednexus.modules.document_intelligence.application.services.ingestion.config import IngestionConfig


@dataclass(slots=True)
class EnginePageOutput:
    """Raw normalized output from an extraction engine for a single page."""

    text: str
    table_rows: list[list[str]] = field(default_factory=list)
    bbox: list[list[float]] = field(default_factory=list)
    confidence: float = 0.0
    timed_out: bool = False
    error: str | None = None


def _parse_docling_document(doc: Any, page_number: int) -> EnginePageOutput:
    """Extract text, table_rows, and bbox from a DoclingDocument for a given page."""
    text = doc.export_to_markdown() if hasattr(doc, "export_to_markdown") else str(doc)
    table_rows: list[list[str]] = []
    bbox: list[list[float]] = []

    for table in getattr(doc, "tables", []) or []:
        grid = getattr(getattr(table, "data", None), "grid", None)
        if grid:
            for row in grid:
                table_rows.append([str(getattr(cell, "text", cell)).strip() for cell in row])

    for item in getattr(doc, "texts", []) or []:
        for prov in getattr(item, "prov", []) or []:
            if getattr(prov, "page_no", page_number) == page_number:
                box = getattr(prov, "bbox", None)
                if box is not None and hasattr(box, "as_tuple"):
                    bbox.append([float(v) for v in box.as_tuple()])

    conf = 0.92 if text.strip() else 0.0
    return EnginePageOutput(text=text.strip(), table_rows=table_rows, bbox=bbox, confidence=conf)


def chunk_docling_document(doc: Any) -> list[dict[str, Any]]:
    """Produce structure-aware RAG chunks with page/bbox provenance via HybridChunker."""
    try:
        from docling.chunking import HybridChunker
    except ImportError:
        return []

    chunker = HybridChunker()
    chunks: list[dict[str, Any]] = []
    for chunk in chunker.chunk(doc):
        prov_boxes: list[list[float]] = []
        pages: list[int] = []
        for item in getattr(getattr(chunk, "meta", None), "doc_items", []) or []:
            for prov in getattr(item, "prov", []) or []:
                if getattr(prov, "page_no", None) is not None:
                    pages.append(int(prov.page_no))
                box = getattr(prov, "bbox", None)
                if box is not None and hasattr(box, "as_tuple"):
                    prov_boxes.append([float(v) for v in box.as_tuple()])
        chunks.append(
            {
                "text": chunker.contextualize(chunk),
                "pages": sorted(set(pages)),
                "bbox": prov_boxes,
            }
        )
    return chunks


def run_docling_page(
    file_path: str | Path,
    page_number: int,
    *,
    config: IngestionConfig | None = None,
) -> EnginePageOutput:
    """Run Docling (Docling Serve or local DocumentConverter) on a single page."""
    cfg = config or IngestionConfig()
    path = Path(file_path)

    if cfg.docling_serve_url:
        try:
            payload = json.dumps(
                {
                    "file_path": str(path),
                    "page_range": [page_number, page_number],
                    "do_ocr": not cfg.docling_disable_ocr_on_native,
                    "model": cfg.docling_model_name,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{cfg.docling_serve_url.rstrip('/')}/v1/convert",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=cfg.docling_page_timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return EnginePageOutput(
                text=str(data.get("text", "")).strip(),
                table_rows=data.get("table_rows", []),
                bbox=data.get("bbox", []),
                confidence=float(data.get("confidence", 0.9)),
            )
        except TimeoutError:
            return EnginePageOutput(text="", confidence=0.0, timed_out=True, error="docling_serve_timeout")
        except Exception as exc:
            return EnginePageOutput(text="", confidence=0.0, error=f"docling_serve_error:{exc}")

    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        pipeline_opts = PdfPipelineOptions(do_ocr=not cfg.docling_disable_ocr_on_native)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_opts)}
        )
        result = converter.convert(str(path), page_range=(page_number, page_number))
        return _parse_docling_document(result.document, page_number)
    except ImportError:
        return EnginePageOutput(text="", confidence=0.0, error="docling_not_installed")
    except TimeoutError:
        return EnginePageOutput(text="", confidence=0.0, timed_out=True, error="docling_timeout")
    except Exception as exc:
        return EnginePageOutput(text="", confidence=0.0, error=f"docling_error:{exc}")
