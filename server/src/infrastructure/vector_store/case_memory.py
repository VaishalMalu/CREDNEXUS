"""Historical Case Memory for contextual benchmarking (never auto-approval)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import BorrowerORM, HistoricalCaseORM


@dataclass(frozen=True)
class SimilarCaseMatch:
    case_id: str
    sector: str
    msme_category: str | None
    requested_amount_inr: float
    decision: str | None
    risk_grade: str | None
    post_sanction_status_12m: str | None
    similarity_score: float


async def find_similar_historical_cases(
    session: AsyncSession,
    *,
    exclude_borrower_id: str,
    sector: str | None,
    requested_amount_inr: float,
    limit: int = 5,
) -> list[SimilarCaseMatch]:
    """Retrieve anonymized historical cases with similar sector and ticket size."""
    stmt = (
        select(HistoricalCaseORM, BorrowerORM)
        .join(BorrowerORM, HistoricalCaseORM.borrower_id == BorrowerORM.borrower_id)
        .where(BorrowerORM.borrower_id != exclude_borrower_id)
        .limit(100)
    )
    rows = (await session.execute(stmt)).all()

    scored: list[SimilarCaseMatch] = []
    for hc, b in rows:
        score = 0.0
        if sector and b.sector and b.sector.lower() == sector.lower():
            score += 0.6
        req = float(hc.requested_amount_inr or 0)
        if req > 0 and requested_amount_inr > 0:
            ratio = min(req, requested_amount_inr) / max(req, requested_amount_inr)
            score += 0.4 * ratio
        if score > 0.2:
            scored.append(
                SimilarCaseMatch(
                    case_id=hc.case_id,
                    sector=b.sector or "Unknown",
                    msme_category=b.msme_category,
                    requested_amount_inr=req,
                    decision=hc.decision,
                    risk_grade=hc.risk_grade,
                    post_sanction_status_12m=hc.post_sanction_status_12m,
                    similarity_score=round(score, 3),
                )
            )
    scored.sort(key=lambda x: x.similarity_score, reverse=True)
    return scored[:limit]
