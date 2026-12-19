"""Shared deterministic SHA-256 hashing helpers."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def compute_snapshot_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 fingerprint of a JSON-serializable payload."""
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
