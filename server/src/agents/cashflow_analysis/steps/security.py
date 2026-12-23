"""Stage 1 (Security): scan untrusted documents and transaction narrations for prompt injection."""

from __future__ import annotations

from typing import Any

from agents.cashflow_analysis.rules import get_default_rules
from orchestration.lifecycle import scan_text_fields_for_injection


def scan_cashflow_inputs(
    context: dict[str, Any], *, max_transactions: int | None = None
) -> list[str]:
    """Scan uploaded document previews and bank narrations using the centralized guard."""
    limit = (
        get_default_rules().security_max_transactions_scanned
        if max_transactions is None
        else max_transactions
    )
    entries: list[tuple[object, str]] = []
    for idx, doc in enumerate(context.get("documents") or []):
        if isinstance(doc, dict):
            entries.append((doc.get("raw_text_preview") or "", f"doc[{idx}].raw_text"))
    for idx, txn in enumerate((context.get("transactions") or [])[:limit]):
        if isinstance(txn, dict):
            entries.append((txn.get("narration") or "", f"txn[{idx}].narration"))
    return scan_text_fields_for_injection(entries)
