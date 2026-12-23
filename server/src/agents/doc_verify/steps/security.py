"""Stage 1 (Security): scan untrusted document fields for prompt-injection attempts."""

from __future__ import annotations

from agents.doc_verify.schemas import ApplicationContext
from orchestration.lifecycle import scan_text_fields_for_injection


def scan_application_documents(context: ApplicationContext) -> list[str]:
    """Scan all document text previews, extracted payloads, and file names for injection flags."""
    entries: list[tuple[object, str]] = []
    for doc in context.documents:
        entries.extend(
            [
                (doc.raw_text_preview or "", f"{doc.document_id}.raw_text"),
                (doc.extracted_payload, f"{doc.document_id}.payload"),
                (doc.file_name, f"{doc.document_id}.file_name"),
            ]
        )
    return scan_text_fields_for_injection(entries)
