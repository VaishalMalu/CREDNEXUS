"""Deterministic Bank Transaction Categorization & Monthly Cash-Flow Analysis.

All classification, monthly aggregation, and recurring obligation detection are
executed deterministically in Python without LLM arithmetic.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from crednexus.agents.features.cashflow_analysis.schemas import (
    CategorizedTransactionEvidence,
    MonthlyCashFlowSummary,
    RecurringObligationItem,
    TransactionCategorySummary,
)

CAT_BUSINESS_SALES = "BUSINESS_SALES"
CAT_INTERNAL_TRANSFER = "INTERNAL_TRANSFER"
CAT_LOAN_PROCEEDS = "LOAN_PROCEEDS"
CAT_OWNER_FUNDS = "OWNER_FUNDS"
CAT_OPERATING_EXPENSES = "OPERATING_EXPENSES"
CAT_EXISTING_LOAN_REPAYMENTS = "EXISTING_LOAN_REPAYMENTS"
CAT_UNCATEGORIZED_UNKNOWN = "UNCATEGORIZED_UNKNOWN"

_TRUSTED_REVENUE_TAGS = {
    "BUSINESS_SALES",
    "SALES",
    "CUSTOMER_RECEIPT",
    "OPERATING_REVENUE",
    "POS_SETTLEMENT",
    "MERCHANT_SETTLEMENT",
}
_TRUSTED_LOAN_REPAYMENT_TAGS = {
    "EMI",
    "LOAN_REPAYMENT",
    "DEBT_SERVICE",
    "BUREAU_EMI",
}
_TRUSTED_OPERATING_EXPENSE_TAGS = {
    "OPERATING_EXPENSE",
    "SALARY",
    "RENT",
    "UTILITY",
    "SUPPLIER",
    "TAX",
    "PAYROLL",
}
_TRUSTED_INTERNAL_TRANSFER_TAGS = {"INTERNAL_TRANSFER", "SELF_TRANSFER", "CONTRA"}
_TRUSTED_LOAN_PROCEEDS_TAGS = {"LOAN_PROCEEDS", "LOAN_DISBURSAL", "DISBURSEMENT"}
_TRUSTED_OWNER_FUNDS_TAGS = {"OWNER_FUNDS", "CAPITAL_INFUSION", "PROMOTER_FUNDS"}

_REVERSAL_OR_BOUNCE_RE = re.compile(
    r"\b(bounce\w*|chq\s*ret\w*|cheque\s*return\w*|dishonour\w*|reversal\w*|rev\s*entry|"
    r"refund\w*|gst\s*refund\w*|tax\s*refund\w*|cashback|chargeback)\b"
)
_LOAN_PROCEEDS_RE = re.compile(
    r"\b(loan\s*disburs\w*|disbursement\w*|term\s*loan\s*credit|od\s*drawdown|"
    r"cc\s*drawdown|od\s*limit\s*credit|cc\s*limit\s*credit|nbfc\s*disb\w*|"
    r"sanction\s*credit|working\s*capital\s*disb\w*)\b"
)
_INTERNAL_TRANSFER_CREDIT_RE = re.compile(
    r"\b(self\s*transfer|from\s*self|to\s*self|self\s*ac\w*|own\s*account|"
    r"inter\s*account|inter-account|inter\s*branch|inter-branch|sweep\s*in|"
    r"fd\s*closure|fd\s*maturity|rd\s*maturity|sister\s*concern|contra\s*entry)\b"
)
_INTERNAL_TRANSFER_DEBIT_RE = re.compile(
    r"\b(self\s*transfer|to\s*self|from\s*self|self\s*ac\w*|own\s*account|"
    r"inter\s*account|inter-account|inter\s*branch|inter-branch|sweep\s*out|"
    r"fd\s*creation|rd\s*installment|sister\s*concern|contra\s*entry)\b"
)
_OWNER_FUNDS_RE = re.compile(
    r"\b(promoter\w*|director\s*loan|director\s*fund\w*|partner\s*capital|"
    r"owner\s*fund\w*|capital\s*infusion|share\s*application|unsecured\s*loan\s*from\s*director)\b"
)
_STRONG_BUSINESS_SALES_RE = re.compile(
    r"\b(customer\s*receipt\w*|sales\s*receipt\w*|sale\s*proceeds|pos\s*settlement\w*|"
    r"card\s*settlement\w*|merchant\s*settlement\w*|upi\s*merchant\s*settlement\w*|"
    r"payment\s*gateway\s*settlement\w*|razorpay\s*settlement\w*|paytm\s*settlement\w*|"
    r"cashfree\s*settlement\w*|export\s*proceeds|export\s*realization|"
    r"trade\s*receivable\s*receipt\w*|collection\s*from\s*customer\w*|"
    r"sales\s*bill\s*receipt\w*|supply\s*of\s*goods\s*receipt\w*|against\s*sales\s*invoice\w*)\b"
)
_CONFIRMED_LOAN_REPAYMENT_RE = re.compile(
    r"\b(emi|term\s*loan|loan\s*repayment\w*|loan\s*installment\w*|loan\s*instalment\w*|"
    r"principal\s*repayment\w*|hdfc\s*loan\w*|icici\s*loan\w*|sbi\s*loan\w*|"
    r"axis\s*loan\w*|kotak\s*loan\w*|bajaj\s*finance\w*|bajaj\s*finserv\w*|"
    r"kreditbee\w*|lendingkart\w*|indifi\w*|flexiloans\w*|tata\s*capital\s*loan\w*|"
    r"chola\s*loan\w*|fullerton\s*loan\w*|iifl\s*loan\w*|nbfc\s*emi\w*|"
    r"nach\s*loan\w*|ecs\s*emi\w*|loan\s*nach|loan\s*ecs)\b"
)
_OPERATING_EXPENSE_RE = re.compile(
    r"\b(salary|salaries|wages|payroll|rent|warehouse\s*rent|office\s*rent|"
    r"lease\s*rent|electricity|power\s*bill|water\s*bill|internet|broadband|"
    r"telecom|gst\s*payment|tds\s*payment|income\s*tax|vendor\s*payment\w*|"
    r"supplier\s*payment\w*|raw\s*material\w*|inventory\s*purchase\w*|freight|"
    r"logistics|transport\s*charges|fuel|diesel|maintenance|repairs|"
    r"bank\s*charges|accounting\s*fee\w*|audit\s*fee\w*)\b"
)
_GENERIC_NACH_ECS_RE = re.compile(r"\b(nach|ecs|auto\s*debit|e-mandate|emandate|mandate)\b")
_YEAR_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

_UNCERTAIN_DOMINANCE_MAX_SHARE = 0.30
_MAX_LINEAGE_SAMPLES = 100


def _resolve_txn_source(txn: dict[str, Any]) -> str:
    explicit = str(txn.get("_source_origin") or "").strip().lower()
    if explicit in ("database", "user_input", "ocr_extraction"):
        return explicit
    if txn.get("_from_ocr"):
        return "ocr_extraction"
    return "database"


def _normalize_pattern_key(narration: str, counterparty: str) -> tuple[str, str]:
    raw = f"{counterparty} {narration}".strip()
    if not raw:
        return "UNLABELLED_DEBIT", ""
    cleaned = raw.lower()
    # Strip dates, UTR/reference digit runs, and separators to group recurring monthly payments
    cleaned = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{2}/\d{2}/\d{2,4}\b", " ", cleaned)
    cleaned = re.sub(r"\d{3,}", " ", cleaned)
    cleaned = re.sub(r"[^a-z]+", " ", cleaned).strip()
    if not cleaned:
        cleaned = "NUMERIC_REF_ONLY"
    return cleaned[:48], raw[:80]


def _classify_credit_leg(
    *,
    narration: str,
    counterparty: str,
    raw_category: str,
    is_cheque_return: int,
    txn_source: str,
    borrower_names: set[str],
) -> tuple[str, str, str | None, str]:
    text = f"{narration} {counterparty}".strip().lower()
    cat_upper = raw_category.strip().upper()
    trusted_tag = txn_source == "database" and bool(cat_upper)

    if is_cheque_return == 1 or _REVERSAL_OR_BOUNCE_RE.search(text):
        return (
            CAT_UNCATEGORIZED_UNKNOWN,
            "CREDIT_REVERSAL_OR_BOUNCE_EXCLUDED",
            "REVERSAL_REFUND_OR_BOUNCE_EXCLUDED",
            "EXCLUDED_REVERSAL_OR_BOUNCE",
        )

    if (trusted_tag and cat_upper in _TRUSTED_LOAN_PROCEEDS_TAGS) or _LOAN_PROCEEDS_RE.search(text):
        prov = "DATABASE_CATEGORY_TAG" if (trusted_tag and cat_upper in _TRUSTED_LOAN_PROCEEDS_TAGS) else "STRONG_NARRATION_EVIDENCE"
        return CAT_LOAN_PROCEEDS, "CREDIT_LOAN_PROCEEDS", None, prov

    if (trusted_tag and cat_upper in _TRUSTED_OWNER_FUNDS_TAGS) or _OWNER_FUNDS_RE.search(text):
        prov = "DATABASE_CATEGORY_TAG" if (trusted_tag and cat_upper in _TRUSTED_OWNER_FUNDS_TAGS) else "STRONG_NARRATION_EVIDENCE"
        return CAT_OWNER_FUNDS, "CREDIT_OWNER_FUNDS", None, prov

    cp_lower = counterparty.strip().lower()
    self_name_hit = any(name in cp_lower or name in text for name in borrower_names if len(name) >= 5)
    if (trusted_tag and cat_upper in _TRUSTED_INTERNAL_TRANSFER_TAGS) or _INTERNAL_TRANSFER_CREDIT_RE.search(text) or self_name_hit:
        prov = "DATABASE_CATEGORY_TAG" if (trusted_tag and cat_upper in _TRUSTED_INTERNAL_TRANSFER_TAGS) else "STRONG_NARRATION_EVIDENCE"
        return CAT_INTERNAL_TRANSFER, "CREDIT_INTERNAL_TRANSFER", None, prov

    # Strong positive evidence required for BUSINESS_SALES; external category labels alone do not qualify.
    if trusted_tag and cat_upper in _TRUSTED_REVENUE_TAGS:
        return CAT_BUSINESS_SALES, "CREDIT_TRUSTED_DB_CATEGORY", None, "DATABASE_CATEGORY_TAG"

    if _STRONG_BUSINESS_SALES_RE.search(text):
        return CAT_BUSINESS_SALES, "CREDIT_STRONG_SALES_EVIDENCE", None, "STRONG_NARRATION_EVIDENCE"

    if cat_upper in _TRUSTED_REVENUE_TAGS and txn_source != "database":
        return (
            CAT_UNCATEGORIZED_UNKNOWN,
            "CREDIT_UNVERIFIED_EXTERNAL_CATEGORY",
            "UNVERIFIED_EXTERNAL_CATEGORY_LABEL",
            f"{txn_source.upper()}_CATEGORY_UNVERIFIED",
        )

    if not text:
        return CAT_UNCATEGORIZED_UNKNOWN, "CREDIT_MISSING_NARRATION", "MISSING_NARRATION", "NO_EVIDENCE"

    return (
        CAT_UNCATEGORIZED_UNKNOWN,
        "CREDIT_WEAK_OR_GENERIC_EVIDENCE",
        "WEAK_OR_GENERIC_EVIDENCE_ONLY",
        "WEAK_OR_GENERIC_TEXT",
    )


def _classify_debit_leg(
    *,
    narration: str,
    counterparty: str,
    raw_category: str,
    is_cheque_return: int,
    txn_source: str,
) -> tuple[str, str, str | None, str]:
    text = f"{narration} {counterparty}".strip().lower()
    cat_upper = raw_category.strip().upper()
    trusted_tag = txn_source == "database" and bool(cat_upper)

    if is_cheque_return == 1 or _REVERSAL_OR_BOUNCE_RE.search(text):
        return (
            CAT_UNCATEGORIZED_UNKNOWN,
            "DEBIT_BOUNCE_OR_RETURN",
            "BOUNCE_OR_RETURN_DEBIT",
            "EXCLUDED_REVERSAL_OR_BOUNCE",
        )

    if (trusted_tag and cat_upper in _TRUSTED_LOAN_REPAYMENT_TAGS) or _CONFIRMED_LOAN_REPAYMENT_RE.search(text):
        prov = "DATABASE_CATEGORY_TAG" if (trusted_tag and cat_upper in _TRUSTED_LOAN_REPAYMENT_TAGS) else "STRONG_NARRATION_EVIDENCE"
        return CAT_EXISTING_LOAN_REPAYMENTS, "DEBIT_CONFIRMED_LOAN_REPAYMENT", None, prov

    if (trusted_tag and cat_upper in _TRUSTED_INTERNAL_TRANSFER_TAGS) or _INTERNAL_TRANSFER_DEBIT_RE.search(text):
        prov = "DATABASE_CATEGORY_TAG" if (trusted_tag and cat_upper in _TRUSTED_INTERNAL_TRANSFER_TAGS) else "STRONG_NARRATION_EVIDENCE"
        return CAT_INTERNAL_TRANSFER, "DEBIT_INTERNAL_TRANSFER", None, prov

    if (trusted_tag and cat_upper in _TRUSTED_OPERATING_EXPENSE_TAGS) or _OPERATING_EXPENSE_RE.search(text):
        prov = "DATABASE_CATEGORY_TAG" if (trusted_tag and cat_upper in _TRUSTED_OPERATING_EXPENSE_TAGS) else "STRONG_NARRATION_EVIDENCE"
        return CAT_OPERATING_EXPENSES, "DEBIT_CONFIRMED_OPERATING_EXPENSE", None, prov

    # Generic NACH/ECS without explicit loan or lender evidence stays separate from confirmed EMIs.
    if _GENERIC_NACH_ECS_RE.search(text):
        return (
            CAT_UNCATEGORIZED_UNKNOWN,
            "DEBIT_UNVERIFIED_NACH_OR_ECS",
            "UNVERIFIED_NACH_OR_ECS_DEBIT",
            "NACH_ECS_WITHOUT_LOAN_EVIDENCE",
        )

    if (cat_upper in _TRUSTED_LOAN_REPAYMENT_TAGS or cat_upper in _TRUSTED_OPERATING_EXPENSE_TAGS) and txn_source != "database":
        return (
            CAT_UNCATEGORIZED_UNKNOWN,
            "DEBIT_UNVERIFIED_EXTERNAL_CATEGORY",
            "UNVERIFIED_EXTERNAL_CATEGORY_LABEL",
            f"{txn_source.upper()}_CATEGORY_UNVERIFIED",
        )

    if not text:
        return CAT_UNCATEGORIZED_UNKNOWN, "DEBIT_MISSING_NARRATION", "MISSING_NARRATION", "NO_EVIDENCE"

    return (
        CAT_UNCATEGORIZED_UNKNOWN,
        "DEBIT_WEAK_OR_GENERIC_EVIDENCE",
        "WEAK_OR_GENERIC_EVIDENCE_ONLY",
        "WEAK_OR_GENERIC_TEXT",
    )


def _detect_recurring_obligations(
    debit_events: list[dict[str, Any]],
    *,
    obligation_bucket: str,
    months_count: int,
) -> list[RecurringObligationItem]:
    """Cluster debit events occurring across >= 2 distinct calendar months within +/-5% amount tolerance."""
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in debit_events:
        if ev["year_month"]:
            by_key[ev["pattern_key"]].append(ev)

    items: list[RecurringObligationItem] = []
    for pattern_key, group in sorted(by_key.items()):
        # Partition group into +/-5% amount clusters so unrelated amounts under one bank prefix don't merge.
        clusters: list[list[dict[str, Any]]] = []
        for ev in sorted(group, key=lambda x: x["debit"]):
            placed = False
            for cl in clusters:
                ref_amt = cl[0]["debit"]
                if ref_amt > 0 and abs(ev["debit"] - ref_amt) / ref_amt <= 0.05:
                    cl.append(ev)
                    placed = True
                    break
            if not placed:
                clusters.append([ev])

        for idx, cl in enumerate(clusters):
            months_obs = sorted({ev["year_month"] for ev in cl if ev["year_month"]})
            if len(months_obs) < 2:
                continue
            total_amt = sum(ev["debit"] for ev in cl)
            avg_amt = round(total_amt / len(cl), 2)
            monthly_eq = round(total_amt / max(len(months_obs), 1), 2) if months_count <= 0 else round(
                total_amt / max(len(months_obs), 1), 2
            )
            suffix = f"#{idx + 1}" if len(clusters) > 1 else ""
            items.append(
                RecurringObligationItem(
                    pattern_key=f"{pattern_key}{suffix}",
                    obligation_bucket=obligation_bucket,
                    representative_narration=cl[0]["rep_narration"],
                    months_observed=months_obs,
                    occurrence_count=len(cl),
                    average_amount_inr=avg_amt,
                    monthly_equivalent_inr=monthly_eq,
                    txn_ids=[ev["txn_id"] for ev in cl[:25]],
                )
            )
    return items


def analyze_bank_transactions(
    transactions: list[dict[str, Any]],
    *,
    borrower: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically categorize bank transactions and aggregate monthly cash flows."""
    borrower_names: set[str] = set()
    if isinstance(borrower, dict):
        for key in ("business_name", "owner_name"):
            val = str(borrower.get(key) or "").strip().lower()
            if len(val) >= 5:
                borrower_names.add(val)

    totals = {
        "business_sales_inr": 0.0,
        "business_sales_count": 0,
        "internal_transfers_inflow_inr": 0.0,
        "internal_transfers_outflow_inr": 0.0,
        "internal_transfers_count": 0,
        "loan_proceeds_inr": 0.0,
        "loan_proceeds_count": 0,
        "owner_funds_inr": 0.0,
        "owner_funds_count": 0,
        "operating_expenses_inr": 0.0,
        "operating_expenses_count": 0,
        "existing_loan_repayments_inr": 0.0,
        "existing_loan_repayments_count": 0,
        "uncategorized_inflows_inr": 0.0,
        "uncategorized_outflows_inr": 0.0,
        "uncategorized_count": 0,
    }

    monthly_acc: dict[str, dict[str, Any]] = {}
    lineage: list[CategorizedTransactionEvidence] = []
    confirmed_debt_events: list[dict[str, Any]] = []
    operating_expense_events: list[dict[str, Any]] = []
    unverified_debit_events: list[dict[str, Any]] = []
    unverified_nach_ecs_count = 0

    for idx, txn in enumerate(transactions):
        txn_id = str(txn.get("txn_id") or f"TXN_{idx + 1}")
        txn_date = str(txn.get("txn_date") or "").strip()
        ym_candidate = txn_date[:7] if len(txn_date) >= 7 else ""
        ym = ym_candidate if _YEAR_MONTH_RE.match(ym_candidate) else None

        credit = float(txn.get("credit") or 0.0)
        debit = float(txn.get("debit") or 0.0)
        raw_bal = txn.get("balance")
        balance = float(raw_bal) if raw_bal is not None else None
        narration = str(txn.get("narration") or "")
        counterparty = str(txn.get("counterparty") or "")
        raw_cat = str(txn.get("txn_category") or "")
        is_bounce = int(txn.get("is_cheque_return") or 0)
        txn_source = _resolve_txn_source(txn)

        if ym is not None:
            bucket = monthly_acc.setdefault(
                ym,
                {
                    "transaction_count": 0,
                    "business_inflows_inr": 0.0,
                    "business_sales_count": 0,
                    "non_operating_inflows_inr": 0.0,
                    "uncategorized_inflows_inr": 0.0,
                    "operating_expenses_inr": 0.0,
                    "operating_expenses_count": 0,
                    "debt_repayments_inr": 0.0,
                    "non_operating_outflows_inr": 0.0,
                    "uncategorized_outflows_inr": 0.0,
                    "balances": [],
                    "dated_balances": [],
                },
            )
            bucket["transaction_count"] += 1
            if balance is not None:
                bucket["balances"].append(balance)
                bucket["dated_balances"].append((txn_date, idx, balance))
        else:
            bucket = None

        credit_cat: str | None = None
        credit_rule: str | None = None
        credit_reason: str | None = None
        credit_prov: str | None = None

        if credit > 0:
            credit_cat, credit_rule, credit_reason, credit_prov = _classify_credit_leg(
                narration=narration,
                counterparty=counterparty,
                raw_category=raw_cat,
                is_cheque_return=is_bounce,
                txn_source=txn_source,
                borrower_names=borrower_names,
            )
            if credit_cat == CAT_BUSINESS_SALES:
                totals["business_sales_inr"] += credit
                totals["business_sales_count"] += 1
                if bucket is not None:
                    bucket["business_inflows_inr"] += credit
                    bucket["business_sales_count"] += 1
            elif credit_cat == CAT_INTERNAL_TRANSFER:
                totals["internal_transfers_inflow_inr"] += credit
                totals["internal_transfers_count"] += 1
                if bucket is not None:
                    bucket["non_operating_inflows_inr"] += credit
            elif credit_cat == CAT_LOAN_PROCEEDS:
                totals["loan_proceeds_inr"] += credit
                totals["loan_proceeds_count"] += 1
                if bucket is not None:
                    bucket["non_operating_inflows_inr"] += credit
            elif credit_cat == CAT_OWNER_FUNDS:
                totals["owner_funds_inr"] += credit
                totals["owner_funds_count"] += 1
                if bucket is not None:
                    bucket["non_operating_inflows_inr"] += credit
            else:
                totals["uncategorized_inflows_inr"] += credit
                totals["uncategorized_count"] += 1
                if bucket is not None:
                    bucket["uncategorized_inflows_inr"] += credit

        debit_cat: str | None = None
        debit_rule: str | None = None
        debit_reason: str | None = None
        debit_prov: str | None = None

        if debit > 0:
            debit_cat, debit_rule, debit_reason, debit_prov = _classify_debit_leg(
                narration=narration,
                counterparty=counterparty,
                raw_category=raw_cat,
                is_cheque_return=is_bounce,
                txn_source=txn_source,
            )
            pattern_key, rep_narration = _normalize_pattern_key(narration, counterparty)
            ev = {
                "txn_id": txn_id,
                "year_month": ym,
                "debit": debit,
                "pattern_key": pattern_key,
                "rep_narration": rep_narration or raw_cat or txn_id,
            }
            if debit_cat == CAT_EXISTING_LOAN_REPAYMENTS:
                totals["existing_loan_repayments_inr"] += debit
                totals["existing_loan_repayments_count"] += 1
                confirmed_debt_events.append(ev)
                if bucket is not None:
                    bucket["debt_repayments_inr"] += debit
            elif debit_cat == CAT_OPERATING_EXPENSES:
                totals["operating_expenses_inr"] += debit
                totals["operating_expenses_count"] += 1
                operating_expense_events.append(ev)
                if bucket is not None:
                    bucket["operating_expenses_inr"] += debit
                    bucket["operating_expenses_count"] += 1
            elif debit_cat == CAT_INTERNAL_TRANSFER:
                totals["internal_transfers_outflow_inr"] += debit
                totals["internal_transfers_count"] += 1
                if bucket is not None:
                    bucket["non_operating_outflows_inr"] += debit
            else:
                totals["uncategorized_outflows_inr"] += debit
                totals["uncategorized_count"] += 1
                unverified_debit_events.append(ev)
                if debit_reason == "UNVERIFIED_NACH_OR_ECS_DEBIT":
                    unverified_nach_ecs_count += 1
                if bucket is not None:
                    bucket["uncategorized_outflows_inr"] += debit

        if len(lineage) < _MAX_LINEAGE_SAMPLES:
            lineage.append(
                CategorizedTransactionEvidence(
                    txn_id=txn_id,
                    txn_date=txn_date,
                    year_month=ym,
                    credit=round(credit, 2),
                    debit=round(debit, 2),
                    balance=round(balance, 2) if balance is not None else None,
                    credit_category=credit_cat,
                    debit_category=debit_cat,
                    credit_rule=credit_rule,
                    debit_rule=debit_rule,
                    uncertain_reason=credit_reason or debit_reason,
                    txn_source=txn_source,
                    category_provenance=credit_prov or debit_prov,
                    narration_excerpt=f"{counterparty} {narration}".strip()[:80],
                )
            )

    monthly_rows: list[MonthlyCashFlowSummary] = []
    for ym in sorted(monthly_acc.keys()):
        b = monthly_acc[ym]
        biz_in = round(b["business_inflows_inr"], 2)
        non_op_in = round(b["non_operating_inflows_inr"], 2)
        unc_in = round(b["uncategorized_inflows_inr"], 2)
        opex = round(b["operating_expenses_inr"], 2)
        debt_rep = round(b["debt_repayments_inr"], 2)
        non_op_out = round(b["non_operating_outflows_inr"], 2)
        unc_out = round(b["uncategorized_outflows_inr"], 2)

        inflow_cand = biz_in + unc_in
        inflow_sufficient = (
            (b["business_sales_count"] > 0 and unc_in <= _UNCERTAIN_DOMINANCE_MAX_SHARE * inflow_cand)
            or (inflow_cand == 0.0 and b["operating_expenses_count"] > 0)
        )

        outflow_cand = opex + unc_out
        opex_sufficient = (
            b["operating_expenses_count"] > 0
            and unc_out <= _UNCERTAIN_DOMINANCE_MAX_SHARE * outflow_cand
        )

        month_sufficient = inflow_sufficient and opex_sufficient
        if month_sufficient:
            net_opcf: float | None = round(biz_in - opex, 2)
            net_after_debt: float | None = round(net_opcf - debt_rep, 2)
        else:
            net_opcf = None
            net_after_debt = None

        bals = b["balances"]
        avg_bal = round(sum(bals) / len(bals), 2) if bals else None
        closing_bal = (
            round(sorted(b["dated_balances"], key=lambda x: (x[0], x[1]))[-1][2], 2)
            if b["dated_balances"]
            else None
        )
        monthly_rows.append(
            MonthlyCashFlowSummary(
                month=ym,
                transaction_count=b["transaction_count"],
                business_inflows_inr=biz_in,
                non_operating_inflows_inr=non_op_in,
                uncategorized_inflows_inr=unc_in,
                operating_expenses_inr=opex,
                debt_repayments_inr=debt_rep,
                non_operating_outflows_inr=non_op_out,
                uncategorized_outflows_inr=unc_out,
                inflow_evidence_sufficient=inflow_sufficient,
                operating_expense_evidence_sufficient=opex_sufficient,
                monthly_evidence_sufficient=month_sufficient,
                net_operating_cash_flow_inr=net_opcf,
                net_cash_flow_after_debt_inr=net_after_debt,
                average_balance_inr=avg_bal,
                closing_balance_inr=closing_bal,
            )
        )

    months_count = len(monthly_rows)
    all_inflow_sufficient = months_count > 0 and all(m.inflow_evidence_sufficient for m in monthly_rows)
    all_opex_sufficient = months_count > 0 and all(m.operating_expense_evidence_sufficient for m in monthly_rows)
    all_months_sufficient = months_count > 0 and all(m.monthly_evidence_sufficient for m in monthly_rows)

    total_inflows_all = (
        totals["business_sales_inr"]
        + totals["internal_transfers_inflow_inr"]
        + totals["loan_proceeds_inr"]
        + totals["owner_funds_inr"]
        + totals["uncategorized_inflows_inr"]
    )
    total_outflows_all = (
        totals["operating_expenses_inr"]
        + totals["existing_loan_repayments_inr"]
        + totals["internal_transfers_outflow_inr"]
        + totals["uncategorized_outflows_inr"]
    )
    uncertain_inflow_share = (
        round(totals["uncategorized_inflows_inr"] / total_inflows_all, 4) if total_inflows_all > 0 else None
    )
    uncertain_outflow_share = (
        round(totals["uncategorized_outflows_inr"] / total_outflows_all, 4) if total_outflows_all > 0 else None
    )

    category_summary = TransactionCategorySummary(
        business_sales_inr=round(totals["business_sales_inr"], 2),
        business_sales_count=totals["business_sales_count"],
        internal_transfers_inflow_inr=round(totals["internal_transfers_inflow_inr"], 2),
        internal_transfers_outflow_inr=round(totals["internal_transfers_outflow_inr"], 2),
        internal_transfers_count=totals["internal_transfers_count"],
        loan_proceeds_inr=round(totals["loan_proceeds_inr"], 2),
        loan_proceeds_count=totals["loan_proceeds_count"],
        owner_funds_inr=round(totals["owner_funds_inr"], 2),
        owner_funds_count=totals["owner_funds_count"],
        operating_expenses_inr=round(totals["operating_expenses_inr"], 2),
        operating_expenses_count=totals["operating_expenses_count"],
        existing_loan_repayments_inr=round(totals["existing_loan_repayments_inr"], 2),
        existing_loan_repayments_count=totals["existing_loan_repayments_count"],
        uncategorized_inflows_inr=round(totals["uncategorized_inflows_inr"], 2),
        uncategorized_outflows_inr=round(totals["uncategorized_outflows_inr"], 2),
        uncategorized_count=totals["uncategorized_count"],
        total_transactions_analyzed=len(transactions),
        inflow_evidence_sufficient=all_inflow_sufficient,
        operating_expense_evidence_sufficient=all_opex_sufficient,
        uncertain_inflow_share=uncertain_inflow_share,
        uncertain_outflow_share=uncertain_outflow_share,
    )

    recurring_debt = _detect_recurring_obligations(
        confirmed_debt_events,
        obligation_bucket="CONFIRMED_LOAN_REPAYMENT",
        months_count=months_count,
    )
    recurring_opex = _detect_recurring_obligations(
        operating_expense_events,
        obligation_bucket="RECURRING_OPERATING_EXPENSE",
        months_count=months_count,
    )
    unverified_recurring = _detect_recurring_obligations(
        unverified_debit_events,
        obligation_bucket="UNVERIFIED_RECURRING_OBLIGATION",
        months_count=months_count,
    )

    avg_biz_inflow = (
        round(sum(m.business_inflows_inr for m in monthly_rows) / months_count, 2)
        if all_inflow_sufficient
        else None
    )
    avg_opex = (
        round(sum(m.operating_expenses_inr for m in monthly_rows) / months_count, 2)
        if all_opex_sufficient
        else None
    )
    avg_debt_rep = (
        round(sum(m.debt_repayments_inr for m in monthly_rows) / months_count, 2)
        if months_count > 0
        else None
    )
    avg_net_cf = (
        round(
            sum(m.net_operating_cash_flow_inr for m in monthly_rows if m.net_operating_cash_flow_inr is not None)
            / months_count,
            2,
        )
        if all_months_sufficient
        else None
    )
    month_balances = [m.average_balance_inr for m in monthly_rows if m.average_balance_inr is not None]
    avg_bal_overall = round(sum(month_balances) / len(month_balances), 2) if month_balances else None

    return {
        "transaction_categorization": category_summary,
        "monthly_cashflow": monthly_rows,
        "recurring_operating_expenses": recurring_opex,
        "recurring_debt_obligations": recurring_debt,
        "unverified_recurring_obligations": unverified_recurring,
        "average_monthly_business_inflow_inr": avg_biz_inflow,
        "average_monthly_operating_expense_inr": avg_opex,
        "average_monthly_debt_repayment_inr": avg_debt_rep,
        "average_monthly_net_cash_flow_inr": avg_net_cf,
        "average_monthly_balance_inr": avg_bal_overall,
        "categorized_transactions_lineage": lineage,
        "dated_months_count": months_count,
        "all_months_evidence_sufficient": all_months_sufficient,
        "unverified_nach_ecs_count": unverified_nach_ecs_count,
    }
