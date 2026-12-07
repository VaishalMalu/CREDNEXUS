"""Local development bootstrapper for SQLite/offline mode.

Loads the complete dataset from d:\\Projects\\VirtusaProject\\dataset\\crednexus_datasets
(1,000 MSME borrowers, applications, KYC, bureau, Udyam, GST returns, ITR records,
financial statements, bank transactions, historical cases, lending policies, and sector benchmarks).
"""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, insert, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    BankTransactionORM,
    BorrowerORM,
    BureauRecordORM,
    FinancialStatementORM,
    GstReturnORM,
    HistoricalCaseORM,
    ItrRecordORM,
    KycRecordORM,
    LendingPolicyORM,
    LoanApplicationORM,
    LoanProductORM,
    RoleORM,
    SectorBenchmarkORM,
    UdyamRecordORM,
    UserORM,
)
from crednexus.infrastructure.database.session import Base, get_engine, get_session_factory
from crednexus.shared.config import get_settings
from crednexus.shared.security.password import hash_password


def _dec(v: str | None) -> Decimal | None:
    if v is None or v == "":
        return None
    return Decimal(str(v))


def _int(v: str | None) -> int | None:
    if v is None or v == "":
        return None
    return int(float(v))


def _date(v: str | None) -> date | None:
    if not v:
        return None
    return date.fromisoformat(v[:10])


def _resolve_dataset_dir(configured: Path) -> Path:
    if configured.exists():
        return configured
    repo_sibling = Path(__file__).resolve().parents[3] / "dataset" / "crednexus_datasets"
    if repo_sibling.exists():
        return repo_sibling
    return configured


async def _bulk_insert_csv(
    session: AsyncSession,
    model: type[Any],
    csv_path: Path,
    mapper: Any,
    batch_size: int = 5000,
) -> int:
    if not csv_path.exists():
        return 0
    batch: list[dict[str, Any]] = []
    total = 0
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            batch.append(mapper(row))
            if len(batch) >= batch_size:
                await session.execute(insert(model), batch)
                total += len(batch)
                batch.clear()
    if batch:
        await session.execute(insert(model), batch)
        total += len(batch)
    return total


async def init_dev_database_if_needed() -> None:
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    Path("./data").mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        application_columns = await conn.run_sync(
            lambda sync_conn: {
                column["name"] for column in inspect(sync_conn).get_columns("loan_applications")
            }
        )
        if "application_details" not in application_columns:
            await conn.execute(
                text(
                    "ALTER TABLE loan_applications "
                    "ADD COLUMN application_details JSON NOT NULL DEFAULT '{}'"
                )
            )

    factory = get_session_factory()
    async with factory() as session:
        existing_roles = (await session.execute(select(func.count(RoleORM.role_id)))).scalar() or 0
        existing_borrowers = (
            await session.execute(select(func.count(BorrowerORM.borrower_id)))
        ).scalar() or 0

    if existing_roles == 0 or existing_borrowers < 100:
        if existing_roles > 0:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
        async with factory() as session:
            dataset_dir = _resolve_dataset_dir(settings.dataset_dir)
            await _seed_core_data(session, dataset_dir)
            await session.commit()


async def _seed_ci_fallback_cases(session: AsyncSession) -> None:
    """Seed minimal CI test cases (CASE00001, CASE00003) when external dataset/ is absent."""
    borrowers = [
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
            user_id=None,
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
    session.add_all(borrowers)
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
                source_type="Regulatory / RBI",
                effective_date="2025-04-01",
                is_active=True,
            ),
            LendingPolicyORM(
                policy_id="POL009",
                category="Cash Flow",
                applies_to="ALL",
                parameter="dscr_bank_verified",
                operator=">=",
                threshold="1.25",
                unit="x",
                severity="Soft flag",
                action_on_breach="Flag",
                rule_text="DSCR >= 1.25x",
                source_type="Private Bank",
                effective_date="2025-04-01",
                is_active=True,
            ),
            KycRecordORM(
                borrower_id="MSME00001",
                pan_masked="AB****1F",
                aadhaar_masked="XXXX-XXXX-1234",
                kyc_mode="DIGILOCKER",
                pan_name_match_score=Decimal("0.98"),
                address_match_score=Decimal("0.95"),
                address_proof_status="Verified",
                video_kyc_status="Pending",
                voice_consent_captured=1,
                sanctions_screen_result="Clear",
                kyc_overall_status="Complete",
                kyc_date=date(2025, 11, 9),
            ),
            UdyamRecordORM(
                udyam_number="UDYAM-TN-01-0000001",
                borrower_id="MSME00001",
                enterprise_name="Surya Mart",
                category_declared="Micro",
                turnover_declared_inr=Decimal("8500000"),
                registration_status="Active",
            ),
        ]
    )
    await session.flush()


def map_lending_policy(row: dict[str, str]) -> dict[str, Any]:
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
    session.add_all(
        [
            RoleORM(role_id="ROLE_BORROWER", role_name="borrower", description="MSME Borrower"),
            RoleORM(role_id="ROLE_OFFICER", role_name="credit_officer", description="Credit Officer"),
            RoleORM(role_id="ROLE_ADMIN", role_name="admin", description="Administrator"),
            RoleORM(role_id="ROLE_AGENT", role_name="agent_system", description="Scoped AI Agent"),
        ]
    )
    await session.flush()

    pw = hash_password("CredNexus@2026")
    session.add_all(
        [
            UserORM(user_id="USR_ADMIN_001", email="admin@crednexus.in", full_name="CredNexus Administrator", password_hash=pw, role_id="ROLE_ADMIN", preferred_language="en"),
            UserORM(user_id="USR_OFFICER_001", email="officer@crednexus.in", full_name="Arvind Krishnan (Credit Officer)", password_hash=pw, role_id="ROLE_OFFICER", preferred_language="en"),
            UserORM(user_id="USR_BORROWER_001", email="borrower@crednexus.in", full_name="Sri Murugan Auto Components", password_hash=pw, role_id="ROLE_BORROWER", preferred_language="ta"),
        ]
    )

    session.add_all(
        [
            LoanProductORM(product_code="WORKING_CAPITAL_TERM", product_name="MSME Working Capital Term Loan", description="Cash-flow backed working capital facility", min_amount_inr=Decimal("100000"), max_amount_inr=Decimal("25000000"), min_tenure_months=12, max_tenure_months=60, base_interest_rate_pct=Decimal("10.75")),
            LoanProductORM(product_code="MSME_TERM_LOAN", product_name="MSME Business Expansion Term Loan", description="Medium-term capex loan", min_amount_inr=Decimal("250000"), max_amount_inr=Decimal("50000000"), min_tenure_months=12, max_tenure_months=84, base_interest_rate_pct=Decimal("10.50")),
            LoanProductORM(product_code="CGTMSE_MSE_LOAN", product_name="CGTMSE Collateral-Free MSE Loan", description="Collateral-free MSE facility", min_amount_inr=Decimal("100000"), max_amount_inr=Decimal("10000000"), min_tenure_months=12, max_tenure_months=60, base_interest_rate_pct=Decimal("11.25"), collateral_free_limit_inr=Decimal("10000000")),
        ]
    )

    if not dataset_dir.exists():
        await _seed_ci_fallback_cases(session)
        return

    # Load 33 lending policies
    await _bulk_insert_csv(
        session,
        LendingPolicyORM,
        dataset_dir / "lending_policies.csv",
        map_lending_policy,
    )

    # Load 12 sector benchmarks
    await _bulk_insert_csv(
        session,
        SectorBenchmarkORM,
        dataset_dir / "preprocessed" / "sector_benchmarks.csv",
        lambda r: {
            "sector": r["sector"],
            "sample_count": _int(r["n"]),
            "median_ebitda_margin": _dec(r["median_ebitda_margin"]),
            "median_current_ratio": _dec(r["median_current_ratio"]),
            "median_tol_tnw": _dec(r["median_tol_tnw"]),
            "median_dscr": _dec(r["median_dscr"]),
            "median_receivable_days": _dec(r["median_receivable_days"]),
            "median_inventory_days": _dec(r["median_inventory_days"]),
            "approval_rate": _dec(r["approval_rate"]),
            "default_rate_on_sanctioned": _dec(r["default_rate_on_sanctioned"]),
        },
    )

    # Load ALL borrowers and applications from dataset
    b_path = dataset_dir / "borrowers.csv"
    if b_path.exists():
        borrower_rows: list[dict[str, Any]] = []
        app_rows: list[dict[str, Any]] = []
        with b_path.open("r", encoding="utf-8") as f:
            for idx, row in enumerate(csv.DictReader(f)):
                bid = row["borrower_id"]
                borrower_rows.append(
                    {
                        "borrower_id": bid,
                        "user_id": "USR_BORROWER_001" if idx == 0 else None,
                        "business_name": row["business_name"],
                        "constitution": row["constitution"],
                        "owner_name": row["owner_name"],
                        "owner_age": _int(row["owner_age"]),
                        "sector": row["sector"],
                        "nic_division": _int(row["nic_division"]),
                        "activity_type": row["activity_type"],
                        "state": row["state"],
                        "district": row["district"],
                        "vintage_years": _dec(row["vintage_years"]),
                        "employees": _int(row["employees"]),
                        "msme_category": row["msme_category"],
                        "annual_turnover_ttm_inr": _dec(row["annual_turnover_ttm_inr"]),
                        "application_date": _date(row["application_date"]),
                        "loan_product": row["loan_product"],
                        "loan_purpose": row["loan_purpose"],
                        "requested_amount_inr": _dec(row["requested_amount_inr"]),
                        "requested_tenure_months": _int(row["requested_tenure_months"]),
                        "proposed_rate_pct": _dec(row["proposed_rate_pct"]),
                        "collateral_type": row["collateral_type"],
                        "collateral_value_inr": _dec(row["collateral_value_inr"]),
                        "data_origin": "crednexus_dataset",
                    }
                )
                app_rows.append(
                    {
                        "case_id": f"CASE{bid.replace('MSME', '')}",
                        "borrower_id": bid,
                        "product_code": "WORKING_CAPITAL_TERM",
                        "application_date": _date(row["application_date"]) or date.today(),
                        "requested_amount_inr": _dec(row["requested_amount_inr"]) or Decimal("500000"),
                        "requested_tenure_months": _int(row["requested_tenure_months"]) or 36,
                        "loan_purpose": row["loan_purpose"],
                        "status": "READY_FOR_REVIEW",
                        "current_stage": "OFFICER_REVIEW",
                        "is_synthetic_demo": False,
                    }
                )
        for i in range(0, len(borrower_rows), 500):
            await session.execute(insert(BorrowerORM), borrower_rows[i : i + 500])
        await session.flush()
        for i in range(0, len(app_rows), 500):
            await session.execute(insert(LoanApplicationORM), app_rows[i : i + 500])
        await session.flush()

    await _bulk_insert_csv(
        session,
        KycRecordORM,
        dataset_dir / "kyc_records.csv",
        lambda r: {
            "borrower_id": r["borrower_id"],
            "pan_masked": r["pan_masked"],
            "aadhaar_masked": r["aadhaar_masked"],
            "kyc_mode": r["kyc_mode"],
            "pan_name_match_score": _dec(r["pan_name_match_score"]),
            "address_match_score": _dec(r["address_match_score"]),
            "address_proof_status": r["address_proof_status"],
            "video_kyc_status": r["video_kyc_status"],
            "voice_consent_captured": _int(r["voice_consent_captured"]),
            "sanctions_screen_result": r["sanctions_screen_result"],
            "kyc_overall_status": r["kyc_overall_status"],
            "kyc_date": _date(r["kyc_date"]),
        },
    )

    await _bulk_insert_csv(
        session,
        BureauRecordORM,
        dataset_dir / "bureau_records.csv",
        lambda r: {
            "borrower_id": r["borrower_id"],
            "bureau_report_date": _date(r["bureau_report_date"]),
            "promoter_bureau_score": _dec(r["promoter_bureau_score"]),
            "commercial_cmr_rank": _dec(r["commercial_cmr_rank"]),
            "active_credit_facilities": _int(r["active_credit_facilities"]),
            "total_outstanding_inr": _dec(r["total_outstanding_inr"]),
            "total_sanctioned_inr": _dec(r["total_sanctioned_inr"]),
            "overdue_amount_inr": _dec(r["overdue_amount_inr"]),
            "max_dpd_12m": _int(r["max_dpd_12m"]),
            "enquiries_6m": _int(r["enquiries_6m"]),
            "written_off_flag": _int(r["written_off_flag"]),
            "settled_flag": _int(r["settled_flag"]),
            "suit_filed_flag": _int(r["suit_filed_flag"]),
        },
    )

    await _bulk_insert_csv(
        session,
        UdyamRecordORM,
        dataset_dir / "udyam_records.csv",
        lambda r: {
            "udyam_number": r["udyam_number"],
            "borrower_id": r["borrower_id"],
            "enterprise_name": r["enterprise_name"],
            "category_declared": r["category_declared"],
            "turnover_declared_inr": _dec(r["turnover_declared_inr"]),
            "registration_status": r["registration_status"],
        },
    )

    await _bulk_insert_csv(
        session,
        GstReturnORM,
        dataset_dir / "gst_returns.csv",
        lambda r: {
            "borrower_id": r["borrower_id"],
            "gstin_masked": r["gstin_masked"],
            "tax_period": r["tax_period"],
            "gstr1_outward_taxable_value": _dec(r["gstr1_outward_taxable_value"]),
            "gstr3b_outward_taxable_value": _dec(r["gstr3b_outward_taxable_value"]),
            "output_tax_liability": _dec(r["output_tax_liability"]),
            "itc_available_gstr2b": _dec(r["itc_available_gstr2b"]),
            "itc_claimed_gstr3b": _dec(r["itc_claimed_gstr3b"]),
            "tax_paid_cash": _dec(r["tax_paid_cash"]),
            "tax_paid_itc": _dec(r["tax_paid_itc"]),
            "due_date": _date(r["due_date"]),
            "filing_date": _date(r["filing_date"]),
            "delay_days": _int(r["delay_days"]),
            "filing_status": r["filing_status"],
            "late_fee_inr": _int(r["late_fee_inr"]),
        },
    )

    await _bulk_insert_csv(
        session,
        ItrRecordORM,
        dataset_dir / "itr_records.csv",
        lambda r: {
            "borrower_id": r["borrower_id"],
            "assessment_year": r["assessment_year"],
            "financial_year": r["financial_year"],
            "itr_form": r["itr_form"],
            "presumptive_44ad": _int(r["presumptive_44ad"]),
            "tax_audit_applicable": _int(r["tax_audit_applicable"]),
            "gross_receipts": _dec(r["gross_receipts"]),
            "net_profit_declared": _dec(r["net_profit_declared"]),
            "total_income": _dec(r["total_income"]),
            "tax_paid": _dec(r["tax_paid"]),
            "filing_date": _date(r["filing_date"]),
            "acknowledgement_no": r["acknowledgement_no"],
            "filed_by_due_date": _int(r["filed_by_due_date"]),
        },
    )

    await _bulk_insert_csv(
        session,
        FinancialStatementORM,
        dataset_dir / "financial_statements.csv",
        lambda r: {
            "borrower_id": r["borrower_id"],
            "financial_year": r["financial_year"],
            "statement_type": r["statement_type"],
            "revenue": _dec(r["revenue"]),
            "cogs": _dec(r["cogs"]),
            "gross_profit": _dec(r["gross_profit"]),
            "employee_cost": _dec(r["employee_cost"]),
            "other_opex": _dec(r["other_opex"]),
            "ebitda": _dec(r["ebitda"]),
            "depreciation": _dec(r["depreciation"]),
            "interest_expense": _dec(r["interest_expense"]),
            "pbt": _dec(r["pbt"]),
            "tax_expense": _dec(r["tax_expense"]),
            "pat": _dec(r["pat"]),
            "total_assets": _dec(r["total_assets"]),
            "working_capital_loans": _dec(r["working_capital_loans"]),
            "term_loans": _dec(r["term_loans"]),
            "current_maturities_term_loans": _dec(r["current_maturities_term_loans"]),
            "net_worth": _dec(r["net_worth"]),
            "trade_payables": _dec(r["trade_payables"]),
            "other_current_liabilities": _dec(r["other_current_liabilities"]),
            "inventory": _dec(r["inventory"]),
            "trade_receivables": _dec(r["trade_receivables"]),
            "cash_and_bank": _dec(r["cash_and_bank"]),
            "other_current_assets": _dec(r["other_current_assets"]),
        },
    )

    await _bulk_insert_csv(
        session,
        BankTransactionORM,
        dataset_dir / "bank_transactions.csv",
        lambda r: {
            "txn_id": r["txn_id"],
            "borrower_id": r["borrower_id"],
            "account_no_masked": r["account_no_masked"],
            "bank_name": r["bank_name"],
            "txn_date": _date(r["txn_date"]),
            "narration": r["narration"],
            "mode": r["mode"],
            "debit": _dec(r["debit"]),
            "credit": _dec(r["credit"]),
            "balance": _dec(r["balance"]),
            "txn_category": r["txn_category"],
            "counterparty": r["counterparty"],
            "is_cheque_return": _int(r["is_cheque_return"]),
        },
    )

    await _bulk_insert_csv(
        session,
        HistoricalCaseORM,
        dataset_dir / "historical_cases.csv",
        lambda r: {
            "case_id": r["case_id"],
            "borrower_id": r["borrower_id"],
            "application_date": _date(r["application_date"]),
            "decision_date": _date(r["decision_date"]),
            "loan_product": r["loan_product"],
            "requested_amount_inr": _dec(r["requested_amount_inr"]),
            "sanctioned_amount_inr": _dec(r["sanctioned_amount_inr"]),
            "sanctioned_rate_pct": _dec(r["sanctioned_rate_pct"]),
            "tenure_months": _int(r["tenure_months"]),
            "decision": r["decision"],
            "primary_reason_code": r["primary_reason_code"],
            "risk_score": _dec(r["risk_score"]),
            "risk_grade": r["risk_grade"],
            "post_sanction_status_12m": r["post_sanction_status_12m"],
            "default_flag": _int(r["default_flag"]),
            "rework_loops": _int(r["rework_loops"]),
        },
    )
