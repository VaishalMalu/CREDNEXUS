"""SHA-256 page-level cache for redacted UnifiedPageResult payloads."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from crednexus.modules.document_intelligence.application.services.ingestion.contracts import UnifiedPageResult


class PageCache:
    """Thread-safe in-memory and optional disk-backed SHA-256 page cache."""

    def __init__(self, cache_dir: str | Path | None = None) -> None:
        self._lock = threading.Lock()
        self._memory: dict[str, dict[str, Any]] = {}
        self._cache_dir = Path(cache_dir) if cache_dir else None
        if self._cache_dir:
            self._cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _key(sha256: str, page: int) -> str:
        return f"{sha256}:{page}"

    def get(self, sha256: str, page: int) -> UnifiedPageResult | None:
        key = self._key(sha256, page)
        with self._lock:
            payload = self._memory.get(key)

        if payload is None and self._cache_dir is not None:
            path = self._cache_dir / f"{sha256}_p{page}.json"
            if path.exists():
                payload = json.loads(path.read_text(encoding="utf-8"))
                with self._lock:
                    self._memory[key] = payload

        if payload is None:
            return None

        return UnifiedPageResult(
            doc_id=payload["doc_id"],
            page=payload["page"],
            sha256=payload["sha256"],
            source_engine=payload["source_engine"],
            confidence=payload["confidence"],
            text=payload["text"],
            table_rows=payload.get("table_rows", []),
            bbox=payload.get("bbox", []),
            cache_hit=True,
        )

    def put(self, result: UnifiedPageResult) -> None:
        """Store only the normalized, already-redacted contract."""
        payload = result.to_dict()
        key = self._key(result.sha256, result.page)
        with self._lock:
            self._memory[key] = payload

        if self._cache_dir is not None:
            path = self._cache_dir / f"{result.sha256}_p{result.page}.json"
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
