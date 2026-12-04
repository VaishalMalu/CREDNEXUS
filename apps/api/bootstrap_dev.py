"""Local development bootstrapper for SQLite/offline mode."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    BorrowerORM,
    LendingPolicyORM,
    LoanApplicationORM,
    LoanProductORM,
    RoleORM,
    UserORM,
)
from crednexus.infrastructure.database.session import Base, get_engine, get_session_factory
from crednexus.shared.config import get_settings
from crednexus.shared.security.password import hash_password


def _dec(value: str | None) -> Decimal | None:
    return Decimal(value) if value else None


def _int(value: str | None) -> int | None:
    return int(float(value)) if value else None


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


def _resolve_dataset_dir(configured: Path) -> Path:
    if configured.exists():
        return configured
    repo_sibling = Path(__file__).resolve().parents[3] / "dataset" / "crednexus_datasets"
    return repo_sibling if repo_sibling.exists() else configured


async def init_dev_database_if_needed() -> None:
    """Create and seed the local SQLite database when it is empty/incomplete."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    async with factory() as session:
        role_count = (await session.execute(select(func.count(RoleORM.role_id)))).scalar() or 0
        borrower_count = (
            await session.execute(select(func.count(BorrowerORM.borrower_id)))
        ).scalar() or 0

    if role_count == 0 or borrower_count < 100:
        if role_count:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
        async with factory() as session:
            await _seed_core_data(session, _resolve_dataset_dir(settings.dataset_dir))
            await session.commit()


async def _seed_ci_fallback_cases(session: AsyncSession) -> None:
    """Seed the deterministic cases and policy needed by CI/offline development."""
    session.add_all(
        [
            BorrowerORM(
                borrower_id="MSME00001",
                user_id="USR_BORROWER_001",
                business_name="Surya Mart",
                constitution="Proprietorship",
                owner_name="Karthik Subramanian",
                sector="Retail Trade",
                state="Tamil Nadu",
                district="Chennai",
                vintage_years=Decimal("4.5"),
                annual_turnover_ttm_inr=Decimal("8500000"),
                application_date=date(2025, 11, 9),
                loan_product="WORKING_CAPITAL_TERM",
                loan_purpose="Working Capital",
                requested_amount_inr=Decimal("2100000"),
                requested_tenure_months=36,
                proposed_rate_pct=Decimal("10.75"),
                data_origin="ci_fixture",
            ),
            BorrowerORM(
                borrower_id="MSME00003",
                business_name="Cauvery Auto Components",
                constitution="Proprietorship",
                owner_name="Ramesh Natarajan",
                sector="Manufacturing",
                state="Tamil Nadu",
                district="Coimbatore",
                vintage_years=Decimal("5.0"),
                annual_turnover_ttm_inr=Decimal("9000000"),
                application_date=date(2025, 11, 10),
                loan_product="WORKING_CAPITAL_TERM",
                loan_purpose="Working Capital",
                requested_amount_inr=Decimal("1200000"),
                requested_tenure_months=36,
                proposed_rate_pct=Decimal("11.00"),
                data_origin="ci_fixture",
            ),
        ]
    )
    await session.flush()

    session.add_all(
        [
            LoanApplicationORM(
                case_id="CASE00001",
                borrower_id="MSME00001",
                product_code="WORKING_CAPITAL_TERM",
                application_date=date(2025, 11, 9),
                requested_amount_inr=Decimal("2100000"),
                requested_tenure_months=36,
                loan_purpose="Working Capital",
                status="READY_FOR_REVIEW",
                current_stage="OFFICER_REVIEW",
                is_synthetic_demo=False,
            ),
            LoanApplicationORM(
                case_id="CASE00003",
                borrower_id="MSME00003",
                product_code="WORKING_CAPITAL_TERM",
                application_date=date(2025, 11, 10),
                requested_amount_inr=Decimal("1200000"),
                requested_tenure_months=36,
                loan_purpose="Working Capital",
                status="READY_FOR_REVIEW",
                current_stage="OFFICER_REVIEW",
                is_synthetic_demo=False,
            ),
        ]
    )
    session.add_all(
        [
            LendingPolicyORM(
                policy_id="POL001",
                category="Cash Flow",
                applies_to="ALL",
                parameter="dscr_bank_verified",
                operator=">=",
                threshold="1.25",
                unit="x",
                severity="Soft flag",
                action_on_breach="Flag",
                rule_text="DSCR >= 1.25x",
                source_type="CI",
                effective_date="2025-04-01",
                is_active=True,
            ),
            LendingPolicyORM(
                policy_id="POL009",
                category="GST",
                applies_to="ALL",
                parameter="gst_revenue_concordance",
                operator=">=",
                threshold="1.25",
                unit="ratio",
                severity="High",
                action_on_breach="Review",
                rule_text="GST revenue concordance >= 1.25",
                source_type="CI",
                effective_date="2025-04-01",
                is_active=True,
            ),
        ]
    )
    await session.flush()


def map_lending_policy(row: dict[str, str]) -> dict[str, Any]:
    """Normalize a lending-policy CSV row for ORM insertion."""
    return {
        "policy_id": row["policy_id"],
        "category": row["category"],
        "applies_to": row["applies_to"],
        "parameter": row["parameter"],
        "operator": row["operator"],
        "threshold": row["threshold"],
        "unit": row.get("unit") or None,
        "severity": row["severity"],
        "action_on_breach": row["action_on_breach"],
        "rule_text": row["rule_text"],
        "source_type": row["source_type"],
        "effective_date": row.get("effective_date") or None,
        "is_active": True,
    }


async def _seed_core_data(session: AsyncSession, dataset_dir: Path) -> None:
    """Seed development accounts/products and deterministic fallback fixtures."""
    session.add_all(
        [
            RoleORM(role_id="ROLE_BORROWER", role_name="borrower", description="MSME Borrower"),
            RoleORM(role_id="ROLE_OFFICER", role_name="credit_officer", description="Credit Officer"),
            RoleORM(role_id="ROLE_ADMIN", role_name="admin", description="Administrator"),
            RoleORM(role_id="ROLE_AGENT", role_name="agent_system", description="Scoped AI Agent"),
        ]
    )
    await session.flush()

    password_hash = hash_password("CredNexus@2026")
    session.add_all(
        [
            UserORM(
                user_id="USR_ADMIN_001", email="admin@crednexus.in",
                full_name="CredNexus Administrator", password_hash=password_hash,
                role_id="ROLE_ADMIN", preferred_language="en",
            ),
            UserORM(
                user_id="USR_OFFICER_001", email="officer@crednexus.in",
                full_name="Arvind Krishnan (Credit Officer)", password_hash=password_hash,
                role_id="ROLE_OFFICER", preferred_language="en",
            ),
            UserORM(
                user_id="USR_BORROWER_001", email="borrower@crednexus.in",
                full_name="Sri Murugan Auto Components", password_hash=password_hash,
                role_id="ROLE_BORROWER", preferred_language="ta",
            ),
        ]
    )
    session.add_all(
        [
            LoanProductORM(
                product_code="WORKING_CAPITAL_TERM",
                product_name="MSME Working Capital Term Loan",
                description="Cash-flow backed working capital facility",
                min_amount_inr=Decimal("100000"),
                max_amount_inr=Decimal("25000000"),
                min_tenure_months=12,
                max_tenure_months=60,
                base_interest_rate_pct=Decimal("10.75"),
            ),
            LoanProductORM(
                product_code="MSME_TERM_LOAN",
                product_name="MSME Business Expansion Term Loan",
                description="Medium-term capex loan",
                min_amount_inr=Decimal("250000"),
                max_amount_inr=Decimal("50000000"),
                min_tenure_months=12,
                max_tenure_months=84,
                base_interest_rate_pct=Decimal("10.50"),
            ),
            LoanProductORM(
                product_code="CGTMSE_MSE_LOAN",
                product_name="CGTMSE Collateral-Free MSE Loan",
                description="Collateral-free MSE facility",
                min_amount_inr=Decimal("100000"),
                max_amount_inr=Decimal("10000000"),
                min_tenure_months=12,
                max_tenure_months=60,
                base_interest_rate_pct=Decimal("11.25"),
                collateral_free_limit_inr=Decimal("10000000"),
            ),
        ]
    )
    await session.flush()

    # The full dataset is an optional local-only dependency and is not checked in.
    # Use the same small deterministic fixture when it is unavailable in CI.
    await _seed_ci_fallback_cases(session)
