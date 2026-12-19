"""Benchmark script for the MSME document ingestion pipeline.

Reports pages/sec, p50/p95 latency (ms), and escalation rate.
"""

from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path

from crednexus.modules.document_intelligence.application.services.ingestion.config import IngestionConfig
from crednexus.modules.document_intelligence.application.services.ingestion.docling_worker import EnginePageOutput
from crednexus.modules.document_intelligence.application.services.ingestion.preflight import PreflightResult
from crednexus.modules.document_intelligence.application.services.ingestion.router import IngestionRouter


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, math.ceil(pct * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def run_benchmark(num_pages: int = 40) -> dict[str, float | int]:
    """Run a synthetic mixed MSME workload (native_text, docling, paddleocr, escalation)."""
    config = IngestionConfig(max_workers=4, confidence_threshold=0.72, enable_escalation=True)

    def mock_preflight(_path: Path, page_number: int, **_kwargs: object) -> PreflightResult:
        if page_number % 4 == 1:
            return PreflightResult(
                passed=True,
                text="GSTR-3B Summary Table Tax Period 04/2025 Taxable Value 1250000 IGST 225000",
                table_rows=[["Period", "Taxable", "IGST"], ["04/2025", "1250000", "225000"]],
                confidence=0.98,
            )
        return PreflightResult(passed=False, text="", reason="scanned_or_complex")

    def mock_docling(_path: Path, page_number: int, **_kwargs: object) -> EnginePageOutput:
        time.sleep(0.015)
        if page_number % 10 == 0:
            return EnginePageOutput(text="blurry table", confidence=0.45)
        return EnginePageOutput(
            text="Balance Sheet FY25 Total Assets 4500000",
            table_rows=[["Item", "FY25"], ["Total Assets", "4500000"]],
            confidence=0.93,
        )

    def mock_paddle(_path: Path, _page_number: int, **_kwargs: object) -> EnginePageOutput:
        time.sleep(0.02)
        return EnginePageOutput(text="INCOME TAX DEPARTMENT PAN ABCDE1234F", confidence=0.89)

    router = IngestionRouter(
        config=config,
        preflight_fn=mock_preflight,
        docling_fn=mock_docling,
        paddle_fn=mock_paddle,
    )

    jobs = [
        ("GST_RETURN" if i % 2 == 0 else "PAN", i)
        for i in range(1, num_pages + 1)
    ]

    t_start = time.perf_counter()
    results = []
    for doc_type, page_num in jobs:
        res = router.process_page(
            file_path=Path(f"synthetic_{page_num}.pdf"),
            doc_id=f"DOC_{page_num}",
            doc_type=doc_type,
            page_number=page_num,
            file_sha256=f"sha_{page_num}",
        )
        results.append(res)
    total_s = max(1e-6, time.perf_counter() - t_start)

    latencies = sorted(r.latency_ms for r in results)
    escalations = sum(1 for r in results if r.escalated)

    return {
        "total_pages": len(results),
        "pages_per_sec": round(len(results) / total_s, 2),
        "p50_latency_ms": round(statistics.median(latencies), 2),
        "p95_latency_ms": round(_percentile(latencies, 0.95), 2),
        "escalation_rate": round(escalations / max(1, len(results)), 4),
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
