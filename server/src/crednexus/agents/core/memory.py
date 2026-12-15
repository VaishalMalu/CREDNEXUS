"""Case memory & session context helpers for CredNexus Agno agents."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.vector_store.case_memory import find_similar_historical_cases


async def build_historical_memory_context(
    session: AsyncSession,
    *,
    borrower_id: str,
    sector: str | None,
    requested_amount_inr: float,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return anonymized similar historical cases as structured Agno session context."""
    matches = await find_similar_historical_cases(
        session,
        exclude_borrower_id=borrower_id,
        sector=sector,
        requested_amount_inr=requested_amount_inr,
        limit=limit,
    )
    return [asdict(match) for match in matches]
