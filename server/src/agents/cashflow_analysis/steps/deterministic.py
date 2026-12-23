"""Stage 2 (Deterministic Processing): verified case financial computation for cashflow."""

from __future__ import annotations

import uuid
from typing import Any

from agents.cashflow_analysis.rules import (
    DEFAULT_OCR_CONFIDENCE_THRESHOLD,
    get_default_rules,
)
from agents.cashflow_analysis.schemas import (
    DocumentQualitySummary,
    OcrReconciliationSummary,
)
from agents.cashflow_analysis.steps.document_quality import (
    _assess_financial_document_quality,
)
from agents.cashflow_analysis.steps.financial_guards import (
    _apply_incomplete_ratio_guards,
    _apply_missing_loan_terms_guard,
    _apply_non_positive_ebitda_guard,
    _reconcile_existing_debt,
)
from agents.cashflow_analysis.steps.input_adapter import (
    _adapt_cashflow_input,
    _extract_agent1_state,
    _safe_float,
)
from agents.cashflow_analysis.steps.ocr_reconciliation import (
    _collect_extracted_document_data,
    _normalize_and_merge_financial_inputs,
    _reconcile_ocr_vs_database,
)
from agents.cashflow_analysis.steps.transaction_analysis import analyze_bank_transactions
from modules.financial_engine.application.services.calculator import (
    calculate_emi,
    compute_case_financial_metrics,
)
from orchestration.contract import (
    AgentExecutionRequest,
    AgentFindingDTO,
    FindingSeverity,
    SharedCaseBlackboard,
)

_LOAN_TERM_DEPENDENT_METRICS = get_default_rules().loan_term_dependent_metrics


def _compute_spec_cashflow_outputs(
    *,
    spec_meta: dict[str, Any],
    merged_inputs: dict[str, Any],
    clean_fs: list[dict[str, Any]],
    metrics: dict[str, Any],
    audited_ebitda_inr: float | None,
    debt_reconciliation: dict[str, Any],
    debt_flags: list[str],
    doc_quality: DocumentQualitySummary,
    ocr_reconciliation: OcrReconciliationSummary,
    evidence_refs: list[str],
    tx_analysis: dict[str, Any],
) -> dict[str, Any]:
    """Compute Page 6 specification output fields with strict eligibility and null-gating."""
    txns = merged_inputs["transactions"]
    txn_count = len(txns)
    bank_months_present = int(metrics.get("bank_months_present") or 0)
    gst_returns = merged_inputs["gst_returns"]
    itr_records = merged_inputs["itr_records"]
    cat_summary = tx_analysis["transaction_categorization"]

    # Strict eligibility: audited EBITDA or verified 6M+ net operating cash flow (inflows - verified opex)
    cash_available_for_debt_service: float | None = None
    non_positive_ebitda = audited_ebitda_inr is not None and audited_ebitda_inr <= 0
    insufficient_bank_opex_evidence = False
    insufficient_bank_inflow_evidence = False
    non_positive_bank_net_cf = False

    if txn_count > 1 and bank_months_present >= 6:
        if audited_ebitda_inr is not None and audited_ebitda_inr > 0:
            cash_available_for_debt_service = round(audited_ebitda_inr / 12.0, 2)
        elif non_positive_ebitda:
            cash_available_for_debt_service = 0.0
        elif (
            tx_analysis["all_months_evidence_sufficient"]
            and tx_analysis["dated_months_count"] >= 6
            and tx_analysis["average_monthly_net_cash_flow_inr"] is not None
        ):
            cash_available_for_debt_service = round(float(tx_analysis["average_monthly_net_cash_flow_inr"]), 2)
            if cash_available_for_debt_service <= 0:
                non_positive_bank_net_cf = True
        else:
            cash_available_for_debt_service = None
            if not cat_summary.operating_expense_evidence_sufficient:
                insufficient_bank_opex_evidence = True
            if not cat_summary.inflow_evidence_sufficient:
                insufficient_bank_inflow_evidence = True

    existing_monthly_debt_service = debt_reconciliation["effective_monthly_debt_service"]

    amount = spec_meta["explicit_amount"]
    rate = spec_meta["explicit_rate_pct"]
    tenure = spec_meta["explicit_tenure_months"]

    missing_amount = amount is None or amount <= 0
    missing_rate = rate is None or rate <= 0
    missing_tenure = tenure is None or tenure <= 0

    proposed_emi: float | None = None
    if not (missing_amount or missing_rate or missing_tenure):
        proposed_emi = calculate_emi(float(amount), float(rate), int(tenure))

    dscr_existing_only: float | None = None
    if (
        cash_available_for_debt_service is not None
        and cash_available_for_debt_service >= 0
        and existing_monthly_debt_service is not None
        and existing_monthly_debt_service > 0
    ):
        dscr_existing_only = round(cash_available_for_debt_service / existing_monthly_debt_service, 4)

    dscr_after_proposed_loan: float | None = None
    if (
        cash_available_for_debt_service is not None
        and cash_available_for_debt_service >= 0
        and proposed_emi is not None
        and existing_monthly_debt_service is not None
    ):
        total_debt_service = existing_monthly_debt_service + proposed_emi
        if total_debt_service > 0:
            dscr_after_proposed_loan = round(cash_available_for_debt_service / total_debt_service, 4)

    flags: list[str] = []
    if txn_count == 1:
        flags.append("Only one sample transaction supplied")
    elif txn_count == 0:
        flags.append("No bank transactions supplied")
    elif bank_months_present < 6:
        flags.append(f"Insufficient bank transaction history ({bank_months_present} month(s) < 6 months)")

    if insufficient_bank_opex_evidence:
        flags.append("Insufficient operating expense evidence to derive cash available for debt service")
    if insufficient_bank_inflow_evidence:
        flags.append("Insufficient verified business inflow evidence to derive cash available for debt service")
    if non_positive_bank_net_cf:
        flags.append("Non-positive net operating cash flow derived from bank statements")
    if tx_analysis["unverified_recurring_obligations"]:
        flags.append(
            f"Unverified recurring obligations detected ({len(tx_analysis['unverified_recurring_obligations'])}); excluded from confirmed debt"
        )
    if tx_analysis["unverified_nach_ecs_count"] > 0:
        flags.append(
            f"Recurring/generic NACH or ECS debits without confirmed loan evidence ({tx_analysis['unverified_nach_ecs_count']})"
        )

    if spec_meta.get("ambiguous_duplicate_txns_count", 0) > 0:
        flags.append(
            f"Potential duplicate transactions without txn_id require review ({spec_meta['ambiguous_duplicate_txns_count']})"
        )
    if spec_meta.get("undated_txns_count", 0) > 0:
        flags.append(
            f"Undated bank transactions present ({spec_meta['undated_txns_count']}); excluded from monthly timeline"
        )

    if non_positive_ebitda:
        flags.append("Non-positive audited EBITDA (zero or operating loss); 14% bank-credit proxy disabled")

    flags.extend(debt_flags)

    if missing_amount:
        flags.append("Missing requested loan amount")
    if missing_rate:
        flags.append("Missing loan interest rate")
    if missing_tenure:
        flags.append("Missing loan tenure")

    if len(clean_fs) == 0:
        flags.append("Missing financial statements")
    if len(gst_returns) == 0:
        flags.append("Missing GST turnover/returns")
    if len(itr_records) == 0 and spec_meta["explicit_itr_business_income"] is None:
        flags.append("Missing ITR records")

    non_loan_incomplete = [
        r for r in ocr_reconciliation.incomplete_or_unavailable_ratios if r not in _LOAN_TERM_DEPENDENT_METRICS
    ]
    if non_loan_incomplete:
        flags.append(f"Incomplete financial statement ratios: {', '.join(non_loan_incomplete)}")
    if doc_quality.missing_financial_docs:
        flags.append(f"Missing financial documents: {', '.join(doc_quality.missing_financial_docs)}")
    if doc_quality.needs_review_docs:
        flags.append(f"Documents marked NEEDS_REVIEW: {', '.join(doc_quality.needs_review_docs)}")
    if doc_quality.low_ocr_docs:
        flags.append(
            f"Low OCR confidence documents: {', '.join(d['document_id'] for d in doc_quality.low_ocr_docs)}"
        )
    if doc_quality.duplicate_docs:
        flags.append(f"Duplicate documents detected: {', '.join(doc_quality.duplicate_docs)}")
    if ocr_reconciliation.untrusted_or_skipped_extractions:
        rejected_desc = ", ".join(
            f"{u['source_doc_id']}:{u['reason']}" for u in ocr_reconciliation.untrusted_or_skipped_extractions[:5]
        )
        flags.append(f"Untrusted OCR extractions excluded ({rejected_desc})")
    if ocr_reconciliation.discrepancies:
        flags.append(f"OCR-vs-database discrepancies: {len(ocr_reconciliation.discrepancies)}")

    # Strict data_quality classification: COMPLETE only when ALL evidence, loan terms, and checks pass
    needs_full_data = (txn_count <= 1) or (bank_months_present < 6) or (len(clean_fs) == 0)
    has_other_incomplete = bool(
        missing_amount
        or len(gst_returns) == 0
        or (len(itr_records) == 0 and spec_meta["explicit_itr_business_income"] is None)
        or non_loan_incomplete
        or doc_quality.missing_financial_docs
        or doc_quality.needs_review_docs
        or doc_quality.low_ocr_docs
        or doc_quality.duplicate_docs
        or ocr_reconciliation.untrusted_or_skipped_extractions
        or ocr_reconciliation.discrepancies
        or doc_quality.open_evidence_gaps > 0
        or bool(debt_flags)
        or spec_meta.get("ambiguous_duplicate_txns_count", 0) > 0
        or spec_meta.get("undated_txns_count", 0) > 0
    )

    if needs_full_data and missing_rate and missing_tenure:
        data_quality = "NEEDS_FULL_DATA_AND_LOAN_RATE_AND_TENURE"
    elif needs_full_data and missing_rate:
        data_quality = "NEEDS_FULL_DATA_AND_LOAN_RATE"
    elif needs_full_data and missing_tenure:
        data_quality = "NEEDS_FULL_DATA_AND_LOAN_TENURE"
    elif needs_full_data:
        data_quality = "NEEDS_FULL_DATA"
    elif has_other_incomplete and missing_rate and missing_tenure:
        data_quality = "INCOMPLETE_FINANCIAL_DATA_AND_LOAN_RATE_AND_TENURE"
    elif has_other_incomplete and missing_rate:
        data_quality = "INCOMPLETE_FINANCIAL_DATA_AND_LOAN_RATE"
    elif has_other_incomplete and missing_tenure:
        data_quality = "INCOMPLETE_FINANCIAL_DATA_AND_LOAN_TENURE"
    elif missing_rate and missing_tenure:
        data_quality = "NEEDS_LOAN_RATE_AND_TENURE"
    elif missing_rate:
        data_quality = "NEEDS_LOAN_RATE"
    elif missing_tenure:
        data_quality = "NEEDS_LOAN_TENURE"
    elif has_other_incomplete:
        data_quality = "INCOMPLETE_FINANCIAL_DATA"
    else:
        data_quality = "COMPLETE"

    valid_evidence_refs: list[str] = []
    for ref in evidence_refs:
        cleaned = str(ref or "").strip()
        if (
            cleaned
            and cleaned.lower() != "none"
            and not cleaned.startswith("PACKAGE:")
            and cleaned not in valid_evidence_refs
        ):
            valid_evidence_refs.append(cleaned)

    return {
        "application_id": spec_meta["application_id"],
        "cash_available_for_debt_service": cash_available_for_debt_service,
        "existing_monthly_debt_service": existing_monthly_debt_service,
        "bank_observed_monthly_emi": debt_reconciliation["bank_observed_monthly_emi"],
        "declared_monthly_repayments": debt_reconciliation["declared_monthly_repayments"],
        "effective_monthly_debt_service": debt_reconciliation["effective_monthly_debt_service"],
        "debt_service_basis": debt_reconciliation["debt_service_basis"],
        "audited_ebitda_inr": audited_ebitda_inr,
        "proposed_emi": proposed_emi,
        "dscr_existing_only": dscr_existing_only,
        "dscr_after_proposed_loan": dscr_after_proposed_loan,
        "data_quality": data_quality,
        "flags": flags,
        "evidence_refs": valid_evidence_refs,
    }


def compute_verified_case_financials(
    context: dict[str, Any],
    *,
    case_id: str = "",
    borrower_id: str = "",
    blackboard: SharedCaseBlackboard | None = None,
    ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD,
    request: AgentExecutionRequest | None = None,
) -> dict[str, Any]:
    """Compute authoritative deterministic cash-flow metrics & Phase 3B breakdown without LLM/A2A side effects."""
    adapted_context, spec_meta = _adapt_cashflow_input(
        request, context, case_id=case_id, borrower_id=borrower_id
    )
    raw_thr = adapted_context.get("ocr_confidence_threshold")
    threshold = float(raw_thr) if raw_thr is not None else float(ocr_confidence_threshold)
    agent1_state = _extract_agent1_state(blackboard, adapted_context)
    collected = _collect_extracted_document_data(agent1_state, blackboard, adapted_context)
    merged_inputs = _normalize_and_merge_financial_inputs(
        adapted_context,
        collected,
        ocr_confidence_threshold=threshold,
        spec_sources_used=spec_meta["spec_sources_used"],
    )

    clean_fs = [
        {k: v for k, v in fs.items() if k != "_from_ocr"}
        for fs in merged_inputs["financial_statements"]
    ]
    clean_txns = [
        {k: v for k, v in tx.items() if k not in ("_from_ocr", "_source_origin")}
        for tx in merged_inputs["transactions"]
    ]
    tx_analysis = analyze_bank_transactions(
        merged_inputs["transactions"],
        borrower=adapted_context.get("borrower"),
    )
    calc_kwargs: dict[str, Any] = {
        "borrower": adapted_context["borrower"],
        "transactions": clean_txns,
        "gst_returns": merged_inputs["gst_returns"],
        "itr_records": merged_inputs["itr_records"],
        "financial_statements": clean_fs,
        "bureau_record": adapted_context.get("bureau"),
    }
    if spec_meta["explicit_rate_pct"] is not None and spec_meta["explicit_rate_pct"] > 0:
        calc_kwargs["proposed_rate_pct"] = spec_meta["explicit_rate_pct"]

    metrics = compute_case_financial_metrics(**calc_kwargs)
    incomplete_ratios, ratio_findings = _apply_incomplete_ratio_guards(metrics, merged_inputs)
    _, loan_term_findings = _apply_missing_loan_terms_guard(metrics, spec_meta)
    audited_ebitda_inr, ebitda_findings = _apply_non_positive_ebitda_guard(metrics, clean_fs)
    debt_reconciliation, debt_flags, debt_findings = _reconcile_existing_debt(
        spec_meta=spec_meta,
        metrics=metrics,
        txns=merged_inputs["transactions"],
    )

    merged_context = {
        **adapted_context,
        "transactions": merged_inputs["transactions"],
        "gst_returns": merged_inputs["gst_returns"],
        "itr_records": merged_inputs["itr_records"],
        "financial_statements": clean_fs,
    }
    doc_quality, dq_findings, evidence_refs = _assess_financial_document_quality(
        agent1_state,
        merged_context,
        metrics,
        ocr_confidence_threshold=threshold,
    )
    ocr_reconciliation, recon_findings = _reconcile_ocr_vs_database(
        adapted_context,
        collected,
        merged_inputs,
        ocr_confidence_threshold=threshold,
    )
    ocr_reconciliation.incomplete_or_unavailable_ratios = incomplete_ratios

    existing_lineage_srcs = {
        str(ptr.get("source_doc_id") or "").strip()
        for ptr in merged_inputs["evidence_lineage"].values()
        if isinstance(ptr, dict)
    }
    for doc in agent1_state["docs"]:
        raw_doc_ref = doc.get("evidence_id") or doc.get("document_id")
        doc_ref = str(raw_doc_ref).strip() if raw_doc_ref is not None else ""
        status_upper = str(doc.get("processing_status", doc.get("status", ""))).strip().upper()
        if (
            not doc_ref
            or doc_ref.lower() == "none"
            or status_upper == "MISSING"
            or bool(doc.get("is_duplicate"))
        ):
            continue
        if doc_ref not in existing_lineage_srcs:
            merged_inputs["evidence_lineage"][f"{doc_ref}._metadata"] = {
                "source_doc_id": doc_ref,
                "doc_type": str(doc.get("doc_type") or "UNKNOWN").upper(),
                "processing_status": status_upper or "UNKNOWN",
                "confidence_score": _safe_float(doc.get("ocr_confidence")),
                "content_extracted": False,
                "verification_level": "DOCUMENT_METADATA_ONLY",
            }
            existing_lineage_srcs.add(doc_ref)

    for ref in merged_inputs["valid_extractions_used"]:
        cleaned = str(ref or "").strip()
        if (
            cleaned
            and cleaned.lower() != "none"
            and not cleaned.startswith("PACKAGE:")
            and cleaned not in evidence_refs
            and len(evidence_refs) < 15
        ):
            evidence_refs.append(cleaned)
    for ptr in merged_inputs["evidence_lineage"].values():
        src_id = str(ptr.get("source_doc_id") or "").strip() if isinstance(ptr, dict) else ""
        if (
            src_id
            and src_id.lower() != "none"
            and not src_id.startswith("PACKAGE:")
            and src_id not in evidence_refs
            and len(evidence_refs) < 15
        ):
            evidence_refs.append(src_id)

    spec_outputs = _compute_spec_cashflow_outputs(
        spec_meta=spec_meta,
        merged_inputs=merged_inputs,
        clean_fs=clean_fs,
        metrics=metrics,
        audited_ebitda_inr=audited_ebitda_inr,
        debt_reconciliation=debt_reconciliation,
        debt_flags=debt_flags,
        doc_quality=doc_quality,
        ocr_reconciliation=ocr_reconciliation,
        evidence_refs=evidence_refs,
        tx_analysis=tx_analysis,
    )

    # Synchronize financial_metrics DSCR with Agent 2 verified Phase 3B surplus when audited EBITDA is absent.
    if audited_ebitda_inr is None:
        verified_cf = spec_outputs["cash_available_for_debt_service"]
        prop_emi = spec_outputs["proposed_emi"]
        bank_emi = spec_outputs["bank_observed_monthly_emi"]
        if verified_cf is not None and verified_cf >= 0 and prop_emi is not None and bank_emi is not None:
            bank_total_oblig = float(prop_emi) + float(bank_emi)
            if bank_total_oblig > 0:
                metrics["dscr_bank_verified"] = round(float(verified_cf) / bank_total_oblig, 4)
                metrics["stressed_dscr_20pct_shock"] = round((float(verified_cf) * 0.80) / bank_total_oblig, 4)
        else:
            metrics["dscr_bank_verified"] = None
            metrics["stressed_dscr_20pct_shock"] = None

    cat_summary = tx_analysis["transaction_categorization"]
    phase3b_findings: list[AgentFindingDTO] = []
    if (
        audited_ebitda_inr is None
        and len(merged_inputs["transactions"]) > 1
        and int(metrics.get("bank_months_present") or 0) >= 6
        and not cat_summary.operating_expense_evidence_sufficient
    ):
        phase3b_findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="INSUFFICIENT_OPERATING_EXPENSE_EVIDENCE",
                severity=FindingSeverity.MEDIUM,
                title="Insufficient verified operating expense evidence for bank-derived cash availability",
                explanation=(
                    "Cash available for debt service was returned as None because audited EBITDA is unavailable "
                    "and verified monthly operating expenses are missing or incomplete."
                ),
                recommended_action="Supply complete 6-month itemized bank narrations or audited financial statements.",
            )
        )
    if tx_analysis["unverified_recurring_obligations"]:
        phase3b_findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="UNVERIFIED_RECURRING_OBLIGATIONS",
                severity=FindingSeverity.MEDIUM,
                title=f"{len(tx_analysis['unverified_recurring_obligations'])} unverified recurring debit pattern(s) flagged",
                explanation=(
                    "Recurring NACH/ECS or unlabelled debits across >=2 months lack explicit loan/lender or "
                    "operating-expense evidence and were kept separate from confirmed EMIs."
                ),
                recommended_action="Verify mandate purpose and lender identity before treating as confirmed debt.",
            )
        )
    if (
        audited_ebitda_inr is None
        and tx_analysis["average_monthly_net_cash_flow_inr"] is not None
        and tx_analysis["average_monthly_net_cash_flow_inr"] <= 0
    ):
        phase3b_findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="NON_POSITIVE_BANK_OPERATING_CASHFLOW",
                severity=FindingSeverity.HIGH,
                title="Non-positive monthly net operating cash flow observed in bank statements",
                explanation=(
                    f"Verified bank net operating cash flow averaged INR "
                    f"{tx_analysis['average_monthly_net_cash_flow_inr']:,.2f}/month."
                ),
                recommended_action="Review operating margin and working-capital burn before credit approval.",
            )
        )

    txn_quality_findings: list[AgentFindingDTO] = []
    if spec_meta.get("ambiguous_duplicate_txns_count", 0) > 0:
        txn_quality_findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="AMBIGUOUS_DUPLICATE_TRANSACTIONS",
                severity=FindingSeverity.LOW,
                title="Ambiguous bank transactions without txn_id flagged for duplicate review",
                explanation=(
                    f"{spec_meta['ambiguous_duplicate_txns_count']} transaction(s) without txn_id matched an "
                    "existing date/amount combination. Records were preserved rather than silently discarded."
                ),
                recommended_action="Verify with borrower/bank statement whether matching-date transactions are distinct.",
            )
        )
    if spec_meta.get("undated_txns_count", 0) > 0:
        txn_quality_findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="UNDATED_BANK_TRANSACTIONS",
                severity=FindingSeverity.LOW,
                title="Undated bank transactions flagged",
                explanation=(
                    f"{spec_meta['undated_txns_count']} transaction(s) lacked a transaction date and were "
                    "excluded from monthly period counts."
                ),
                recommended_action="Inspect source statement and supply missing transaction dates.",
            )
        )

    all_findings = [
        *dq_findings,
        *ratio_findings,
        *loan_term_findings,
        *ebitda_findings,
        *debt_findings,
        *txn_quality_findings,
        *phase3b_findings,
        *recon_findings,
    ]
    return {
        "spec_meta": spec_meta,
        "merged_inputs": merged_inputs,
        "tx_analysis": tx_analysis,
        "cat_summary": cat_summary,
        "metrics": metrics,
        "doc_quality": doc_quality,
        "ocr_reconciliation": ocr_reconciliation,
        "spec_outputs": spec_outputs,
        "all_findings": all_findings,
    }

def build_deterministic_summary(
    *,
    spec_outputs: dict[str, Any],
    metrics: dict[str, Any],
    doc_quality: DocumentQualitySummary,
) -> str:
    """Format the locked deterministic summary string passed to reasoning and fallback reports."""
    return (
        f"Application {spec_outputs['application_id']}: "
        f"Annualised bank credits: INR {metrics['annualised_bank_credits_inr']:,.2f}; "
        f"Cash available for debt service: {spec_outputs['cash_available_for_debt_service']}; "
        f"Bank-observed EMI: {spec_outputs['bank_observed_monthly_emi']}; "
        f"Declared repayments: {spec_outputs['declared_monthly_repayments']}; "
        f"Effective monthly debt service: {spec_outputs['effective_monthly_debt_service']}; "
        f"Proposed EMI: {spec_outputs['proposed_emi']}; "
        f"DSCR existing only: {spec_outputs['dscr_existing_only']}; "
        f"DSCR after proposed loan: {spec_outputs['dscr_after_proposed_loan']}; "
        f"FOIR: {metrics['foir']}; GST vs Bank mismatch: {metrics['gst_vs_bank_mismatch_pct']}. "
        f"Data quality={spec_outputs['data_quality']} "
        f"(Agent 1={doc_quality.agent1_status}, flags={len(spec_outputs['flags'])})."
    )
