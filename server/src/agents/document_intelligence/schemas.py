"""Pydantic schemas for Document Intelligence feature."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DocumentChecklistOutput(BaseModel):
    total_documents: int = 0
    flagged_or_pending: int = 0
    constitution_checklist: dict[str, Any] = Field(default_factory=dict)
