"""Deterministic SHA-256 idempotency key builder for verification runs."""

from __future__ import annotations

import hashlib
import json

from agents.doc_verify.schemas.input import ApplicationContext
from agents.doc_verify.schemas.rules import ValidationRuleSet


def compute_idempotency_key(
    *,
    context: ApplicationContext,
    rules: ValidationRuleSet,
    explicit_key: str | None = None,
) -> str:
    """Compute a stable idempotency key covering app data, doc versions/hashes, and ruleset."""
    if explicit_key and explicit_key.strip():
        return hashlib.sha256(
            f"{context.application_id}:{explicit_key.strip()}".encode("utf-8")
        ).hexdigest()

    doc_digests = sorted(
        [
            {
                "document_id": d.document_id,
                "version": d.current_version,
                "sha256": d.sha256 or "",
                "doc_type": d.doc_type,
                "status": d.processing_status,
                "ocr_confidence": d.ocr_confidence,
                "field_count": len(d.extracted_fields),
                "payload_hash": hashlib.sha256(
                    json.dumps(d.extracted_payload, sort_keys=True, default=str).encode("utf-8")
                ).hexdigest(),
            }
            for d in context.documents
        ],
        key=lambda item: item["document_id"],
    )
    fingerprint = {
        "application_id": context.application_id,
        "borrower_id": context.borrower.borrower_id,
        "ruleset_version": rules.ruleset_version,
        "rules_hash": hashlib.sha256(
            rules.model_dump_json().encode("utf-8")
        ).hexdigest(),
        "documents": doc_digests,
        "gst_count": len(context.existing_gst_returns),
        "itr_count": len(context.existing_itr_records),
        "fs_count": len(context.existing_financial_statements),
    }
    canonical = json.dumps(fingerprint, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
