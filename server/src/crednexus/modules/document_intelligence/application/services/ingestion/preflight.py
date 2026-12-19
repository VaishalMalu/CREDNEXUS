"""Pre-flight per-page native text and vector table extraction."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from crednexus.modules.document_intelligence.application.services.ingestion.config import IngestionConfig


@dataclass(slots=True)
class PreflightResult:
    """Result of per-page native text/vector table inspection."""

    passed: bool
    text: str
    table_rows: list[list[str]] = field(default_factory=list)
    bbox: list[list[float]] = field(default_factory=list)
    confidence: float = 0.0
    reason: str = ""


def _tables_parse_cleanly(table_rows: list[list[str]]) -> bool:
    if not table_rows:
        return True
    col_counts = {len(r) for r in table_rows if r}
    # Clean vector tables have consistent column counts and non-empty cells
    return len(col_counts) <= 2 and any(any(cell.strip() for cell in row) for row in table_rows)


def evaluate_preflight_text(
    text: str,
    *,
    table_rows: list[list[str]] | None = None,
    bbox: list[list[float]] | None = None,
    config: IngestionConfig | None = None,
) -> PreflightResult:
    """Determine if embedded text density and vector tables are sufficient to skip OCR."""
    cfg = config or IngestionConfig()
    rows = table_rows or []
    boxes = bbox or []
    stripped = text.strip()

    if len(stripped) < cfg.preflight_min_chars:
        return PreflightResult(
            passed=False,
            text=stripped,
            table_rows=rows,
            bbox=boxes,
            confidence=0.0,
            reason="insufficient_text_density",
        )

    alnum_count = sum(1 for ch in stripped if ch.isalnum())
    alnum_ratio = alnum_count / max(1, len(stripped))
    if alnum_ratio < cfg.preflight_min_alnum_ratio:
        return PreflightResult(
            passed=False,
            text=stripped,
            table_rows=rows,
            bbox=boxes,
            confidence=0.2,
            reason="low_alnum_ratio",
        )

    if not _tables_parse_cleanly(rows):
        return PreflightResult(
            passed=False,
            text=stripped,
            table_rows=rows,
            bbox=boxes,
            confidence=0.5,
            reason="malformed_vector_tables",
        )

    return PreflightResult(
        passed=True,
        text=stripped,
        table_rows=rows,
        bbox=boxes,
        confidence=0.98,
        reason="native_text_sufficient",
    )


def extract_native_page(
    file_path: str | Path,
    page_number: int,
    *,
    config: IngestionConfig | None = None,
) -> PreflightResult:
    """Extract embedded text and vector tables from a single PDF page (1-indexed)."""
    path = Path(file_path)
    if path.suffix.lower() != ".pdf":
        return PreflightResult(passed=False, text="", reason="non_pdf_input")

    text = ""
    table_rows: list[list[str]] = []
    bbox: list[list[float]] = []

    try:
        import fitz  # PyMuPDF

        with fitz.open(str(path)) as doc:
            if 1 <= page_number <= len(doc):
                page = doc[page_number - 1]
                text = page.get_text("text") or ""
                for b in page.get_text("blocks") or []:
                    if len(b) >= 4:
                        bbox.append([float(b[0]), float(b[1]), float(b[2]), float(b[3])])
                if hasattr(page, "find_tables"):
                    tables = page.find_tables()
                    for tbl in getattr(tables, "tables", []) or []:
                        for row in tbl.extract() or []:
                            table_rows.append([str(c or "").strip() for c in row])
    except ImportError:
        return PreflightResult(passed=False, text="", reason="pymupdf_unavailable")
    except Exception as exc:
        return PreflightResult(passed=False, text="", reason=f"preflight_error:{exc}")

    return evaluate_preflight_text(text, table_rows=table_rows, bbox=bbox, config=config)
