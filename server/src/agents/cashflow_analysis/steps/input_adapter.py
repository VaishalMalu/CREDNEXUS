"""Input schema adaptation and Agent 1 blackboard state extraction for cashflow_analysis."""

from __future__ import annotations

from typing import Any

from agents.cashflow_analysis.rules import get_default_rules
from orchestration.contract import AgentExecutionRequest, SharedCaseBlackboard

_RULES = get_default_rules()
_FINANCIAL_DOC_KEYWORDS = _RULES.financial_doc_keywords
_FINANCIAL_DOC_TYPES = set(_RULES.financial_doc_types)


def _normalize_period_key(value: Any) -> str:
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _canonical_financial_doc_type(doc_type: str, file_name: str = "") -> str | None:
    upper_dt = doc_type.strip().upper()
    if upper_dt in _FINANCIAL_DOC_TYPES:
        return upper_dt
    blob = f"{upper_dt} {file_name.upper()}"
    for canonical, keywords in _FINANCIAL_DOC_KEYWORDS.items():
        if any(kw in blob for kw in keywords):
            return canonical
    return None


def _safe_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _adapt_cashflow_input(
    request: AgentExecutionRequest | None,
    context: dict[str, Any],
    *,
    case_id: str = "",
    borrower_id: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Adapt Page 6 spec input JSON into legacy Agent 2/calculator inputs without overwriting DB primary records.

    Keeps ``application_id`` strictly separate from ``borrower_id``.
    """
    payload = request.input_payload if (request is not None and isinstance(request.input_payload, dict)) else {}
    req_case_id = request.case_id if request is not None else case_id
    req_borrower_id = request.borrower_id if request is not None else borrower_id
    application_id = str(
        context.get("application_id")
        or context.get("case_id")
        or payload.get("application_id")
        or req_case_id
        or ""
    )

    raw_borrower = context.get("borrower")
    borrower: dict[str, Any] = dict(raw_borrower) if isinstance(raw_borrower, dict) else {}
    if not borrower.get("borrower_id") and req_borrower_id:
        borrower["borrower_id"] = req_borrower_id

    requested_loan = context.get("requested_loan")
    req_loan_dict = requested_loan if isinstance(requested_loan, dict) else {}

    explicit_amount = _safe_float(borrower.get("requested_amount_inr"))
    if explicit_amount is None:
        explicit_amount = _safe_float(req_loan_dict.get("amount"))
        if explicit_amount is not None:
            borrower["requested_amount_inr"] = explicit_amount

    explicit_tenure = _safe_int(borrower.get("requested_tenure_months"))
    if explicit_tenure is None:
        explicit_tenure = _safe_int(req_loan_dict.get("tenure_months"))
        if explicit_tenure is not None:
            borrower["requested_tenure_months"] = explicit_tenure

    explicit_rate_pct = _safe_float(borrower.get("proposed_rate_pct"))
    if explicit_rate_pct is None:
        for rate_candidate in (
            req_loan_dict.get("interest_rate_pct"),
            req_loan_dict.get("rate_pct"),
            req_loan_dict.get("proposed_rate_pct"),
            context.get("proposed_rate_pct"),
            context.get("interest_rate_pct"),
        ):
            parsed_rate = _safe_float(rate_candidate)
            if parsed_rate is not None:
                explicit_rate_pct = parsed_rate
                break

    spec_sources_used: list[str] = []

    # Primary DB transactions; supplement with bank_transactions using explicit txn_id deduplication.
    # Ambiguous matches without txn_id are preserved and flagged for review; undated rows are preserved and flagged.
    db_txns = list(context.get("transactions") or [])
    adapted_txns = [{**t, "_source_origin": t.get("_source_origin", "database")} for t in db_txns]
    raw_bank_txns = context.get("bank_transactions")
    ambiguous_duplicate_txns_count = 0
    undated_txns_count = 0
    if isinstance(raw_bank_txns, list) and raw_bank_txns:
        seen_txn_ids = {str(t["txn_id"]) for t in adapted_txns if t.get("txn_id")}
        seen_non_id_sigs = {
            (
                str(t.get("txn_date") or "").strip(),
                round(float(t.get("credit") or 0.0), 2),
                round(float(t.get("debit") or 0.0), 2),
            )
            for t in db_txns
            if str(t.get("txn_date") or "").strip()
        }
        added_spec_txns = False
        for idx, item in enumerate(raw_bank_txns):
            if not isinstance(item, dict):
                continue
            txn_date = str(item.get("txn_date") or item.get("date") or "").strip()
            credit = _safe_float(item.get("credit")) or 0.0
            debit = _safe_float(item.get("debit")) or 0.0
            counterparty = str(item.get("counterparty") or "").strip()
            txn_id = str(item.get("txn_id") or "").strip()

            if txn_id:
                if txn_id in seen_txn_ids:
                    continue
                seen_txn_ids.add(txn_id)
            else:
                if txn_date:
                    sig = (txn_date, round(credit, 2), round(debit, 2))
                    if sig in seen_non_id_sigs:
                        ambiguous_duplicate_txns_count += 1
                    else:
                        seen_non_id_sigs.add(sig)

            if not txn_date:
                undated_txns_count += 1

            mapped_txn: dict[str, Any] = {
                "txn_id": txn_id or f"INP_TXN_{idx + 1}",
                "txn_date": txn_date,
                "credit": credit,
                "debit": debit,
                "balance": _safe_float(item.get("balance")),
                "is_cheque_return": int(item.get("is_cheque_return") or 0),
                "_source_origin": "user_input",
            }
            if item.get("narration") is not None:
                mapped_txn["narration"] = item["narration"]
            if counterparty:
                mapped_txn["counterparty"] = counterparty
            if item.get("txn_category") is not None:
                mapped_txn["txn_category"] = item["txn_category"]
            adapted_txns.append(mapped_txn)
            added_spec_txns = True
        if added_spec_txns:
            spec_sources_used.append("input_bank_transactions")

    # Primary DB GST returns; supplement missing tax_periods from gst_turnover
    db_gst = list(context.get("gst_returns") or [])
    adapted_gst = [dict(g) for g in db_gst]
    raw_gst = context.get("gst_turnover")
    gst_items = (
        [raw_gst]
        if isinstance(raw_gst, dict)
        else ([g for g in raw_gst if isinstance(g, dict)] if isinstance(raw_gst, list) else [])
    )
    if gst_items:
        seen_gst_periods = {
            _normalize_period_key(g.get("tax_period")) for g in adapted_gst if g.get("tax_period")
        }
        added_spec_gst = False
        for item in gst_items:
            period_raw = str(item.get("tax_period") or item.get("period") or "").strip()
            period_key = _normalize_period_key(period_raw)
            taxable = _safe_float(
                item.get("gstr3b_outward_taxable_value")
                if item.get("gstr3b_outward_taxable_value") is not None
                else item.get("taxable_turnover")
            )
            if taxable is None:
                continue
            if period_raw:
                if period_key in seen_gst_periods:
                    continue
                seen_gst_periods.add(period_key)
            elif db_gst or adapted_gst:
                continue
            gst_row: dict[str, Any] = {
                "tax_period": period_raw or "SPEC_INPUT",
                "gstr3b_outward_taxable_value": taxable,
            }
            for opt_key in ("gstr1_outward_taxable_value", "itc_available_gstr2b", "itc_claimed_gstr3b", "delay_days"):
                if item.get(opt_key) is not None:
                    gst_row[opt_key] = item[opt_key]
            adapted_gst.append(gst_row)
            added_spec_gst = True
        if added_spec_gst:
            spec_sources_used.append("input_gst_turnover")

    # Primary DB ITR records; keep itr_summary.business_income separate (never equate to gross_receipts)
    db_itr = list(context.get("itr_records") or [])
    adapted_itr = [dict(i) for i in db_itr]
    raw_itr = context.get("itr_summary")
    itr_dict = raw_itr if isinstance(raw_itr, dict) else {}
    explicit_itr_business_income = _safe_float(itr_dict.get("business_income"))
    explicit_itr_gross = _safe_float(
        itr_dict.get("gross_receipts") if itr_dict.get("gross_receipts") is not None else itr_dict.get("gross_turnover")
    )
    if explicit_itr_gross is not None:
        seen_itr_years = {
            _normalize_period_key(i.get("financial_year")) for i in adapted_itr if i.get("financial_year")
        }
        fy_raw = str(itr_dict.get("financial_year") or itr_dict.get("period") or "").strip()
        fy_key = _normalize_period_key(fy_raw)
        if (fy_raw and fy_key not in seen_itr_years) or (not fy_raw and not db_itr):
            adapted_itr.append(
                {
                    "financial_year": fy_raw or "SPEC_INPUT",
                    "gross_receipts": explicit_itr_gross,
                }
            )
            spec_sources_used.append("input_itr_summary")

    existing_debt = context.get("existing_debt")
    debt_dict = existing_debt if isinstance(existing_debt, dict) else {}
    explicit_existing_monthly_debt_service = _safe_float(debt_dict.get("monthly_repayments"))

    adapted_context = {
        **context,
        "borrower": borrower,
        "transactions": adapted_txns,
        "gst_returns": adapted_gst,
        "itr_records": adapted_itr,
    }
    spec_meta = {
        "application_id": application_id,
        "explicit_amount": explicit_amount,
        "explicit_tenure_months": explicit_tenure,
        "explicit_rate_pct": explicit_rate_pct,
        "explicit_existing_monthly_debt_service": explicit_existing_monthly_debt_service,
        "explicit_itr_business_income": explicit_itr_business_income,
        "spec_sources_used": spec_sources_used,
        "ambiguous_duplicate_txns_count": ambiguous_duplicate_txns_count,
        "undated_txns_count": undated_txns_count,
    }
    return adapted_context, spec_meta


def _extract_agent1_state(
    blackboard: SharedCaseBlackboard | None,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Read upstream Document Verification outputs from SharedCaseBlackboard with fallbacks."""
    doc_runs = (
        [r for r in blackboard.execution_history if r.agent_name == "doc_verify_agent"]
        if blackboard is not None
        else []
    )
    agent1_status = doc_runs[-1].status.value if doc_runs else "NOT_RUN"

    raw_checklist = (
        blackboard.extracted_fields.get("constitution_checklist")
        if blackboard is not None
        else context.get("constitution_checklist")
    )
    checklist = raw_checklist if isinstance(raw_checklist, dict) else None

    docs = (
        list(blackboard.documents)
        if blackboard is not None and blackboard.documents
        else list(context.get("documents") or [])
    )
    gaps = (
        list(blackboard.evidence_gaps)
        if blackboard is not None and blackboard.evidence_gaps
        else list(context.get("evidence_gaps") or [])
    )
    doc_messages = (
        [
            m
            for m in blackboard.a2a_messages
            if m.sender_agent == "doc_verify_agent" and m.recipient_agent == "cashflow_agent"
        ]
        if blackboard is not None
        else []
    )
    return {
        "agent1_status": agent1_status,
        "checklist": checklist,
        "docs": docs,
        "gaps": gaps,
        "doc_messages": doc_messages,
    }
