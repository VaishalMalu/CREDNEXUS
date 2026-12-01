"""Secure local/object file storage with MIME validation, size limits, and SHA-256."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from crednexus.shared.config import get_settings
from crednexus.shared.exceptions import ValidationError

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/csv",
    "application/json",
    "image/png",
    "image/jpeg",
    "video/webm",
    "video/mp4",
    "audio/webm",
    "audio/wav",
}


def store_uploaded_bytes(
    *,
    case_id: str,
    file_name: str,
    content_type: str,
    data: bytes,
) -> tuple[str, str, int]:
    """Validate and store uploaded bytes, returning (storage_uri, sha256, size_bytes)."""
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) == 0:
        raise ValidationError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise ValidationError(f"File exceeds maximum size of {settings.max_upload_size_mb} MB.")

    clean_mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if clean_mime not in ALLOWED_MIME_TYPES:
        raise ValidationError(
            f"Unsupported MIME type '{clean_mime}'.",
            details={"allowed": sorted(ALLOWED_MIME_TYPES)},
        )

    sha256 = hashlib.sha256(data).hexdigest()
    safe_name = Path(file_name).name.replace(" ", "_")
    target_dir = settings.file_storage_dir / case_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{uuid.uuid4().hex[:8]}_{safe_name}"
    target_path.write_bytes(data)
    return str(target_path), sha256, len(data)
