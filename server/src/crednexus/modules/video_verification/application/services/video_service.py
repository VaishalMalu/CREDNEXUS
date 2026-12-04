"""Consent-based Video Verification Session Service.

Does not claim automated biometric liveness or deepfake detection; routes recorded
sessions and verification checklists for mandatory human Credit Officer review.
"""

from __future__ import annotations

from typing import Any

DEFAULT_VIDEO_CHECKLIST: list[dict[str, Any]] = [
    {"item_id": "VC_CONSENT", "label": "Explicit borrower consent captured on record", "checked": False},
    {"item_id": "VC_OWNER_PRESENCE", "label": "Business owner / authorized signatory present on video", "checked": False},
    {"item_id": "VC_PREMISES", "label": "Business signage / operational premises shown", "checked": False},
    {"item_id": "VC_ORIGINAL_KYC", "label": "Original PAN / Udyam certificate displayed for officer review", "checked": False},
]


def get_default_checklist() -> list[dict[str, Any]]:
    return [dict(item) for item in DEFAULT_VIDEO_CHECKLIST]
