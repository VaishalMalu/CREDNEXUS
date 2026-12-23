"""Cash-Flow Analysis Agent (AGT_CASH_02)."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agno.agent import Agent
from agno.workflow import Condition, Step, StepInput, StepOutput, Workflow

from agents.cashflow_analysis.prompts import (
    CASHFLOW_AGENT_INSTRUCTIONS,
    CASHFLOW_AGENT_NAME,
    CASHFLOW_AGENT_ROLE,
    CASHFLOW_SYSTEM_PROMPT,
)
from agents.cashflow_analysis.schemas import (
    CashFlowAnalysisOutput,
    CashFlowNarrativeReport,
    DocumentQualitySummary,
    OcrDiscrepancyItem,
    OcrReconciliationSummary,
)
from agents.cashflow_analysis.tools import CashFlowToolkit
from agents.cashflow_analysis.transaction_analyzer import analyze_bank_transactions
from config import PlatformSettings
from infrastructure.audit import compute_snapshot_hash
from infrastructure.security import (
    default_agent_guardrails,
    mask_pii,
    scan_document_fields,
    verify_source_immutability,
    wrap_untrusted_payload,
)
from modules.document_intelligence.application.services.pdf_extractor import (
    extract_document_content,
)
from modules.document_intelligence.domain.schemas import ExtractedCaseDocumentPackage
from modules.financial_engine.application.services.calculator import (
    calculate_emi,
    compute_case_financial_metrics,
)
from orchestration.base import BaseUnderwritingAgent, hash_payload
from orchestration.contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    AgentFindingDTO,
    FindingSeverity,
    SharedCaseBlackboard,
)
from orchestration.models import (
    DeterministicFallbackModel,
    build_agno_model,
    resolve_platform_settings,
)

logger = logging.getLogger(__name__)

DEFAULT_OCR_CONFIDENCE_THRESHOLD = 0.70
_OCR_RECONCILIATION_TOLERANCE_PCT = 0.10

_FINANCIAL_CHECKLIST_CODES: tuple[str, ...] = (
    "BANK_STATEMENT_6M",
    "ITR_2Y",
    "AUDITED_FS_2Y",
    "AUDITOR_DIRECTOR_REPORT",
    "FINANCIAL_PROJECTIONS",
)

_FINANCIAL_DOC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "BANK_STATEMENT": ("BANK", "STATEMENT"),
    "ITR": ("ITR",),
    "FINANCIAL_STATEMENT": ("BALANCE_SHEET", "FINANCIAL", "PROFIT_LOSS", "AUDITED"),
    "GST_RETURN": ("GST", "GSTR"),
}

_FINANCIAL_DOC_TYPES: set[str] = {
    "BANK_STATEMENT",
    "GST_RETURN",
    "ITR",
    "FINANCIAL_STATEMENT",
}

_OUTSIDE_LIABILITY_FIELDS: tuple[str, ...] = (
    "working_capital_loans",
    "term_loans",
    "current_maturities_term_loans",
    "trade_payables",
    "other_current_liabilities",
)

_DEBT_CATEGORY_FIELDS: tuple[str, ...] = (
    "working_capital_loans",
    "term_loans",
    "current_maturities_term_loans",
)

_CURRENT_RATIO_LIAB_FIELDS: tuple[str, ...] = (
    "working_capital_loans",
    "current_maturities_term_loans",
    "trade_payables",
    "other_current_liabilities",
)

_CURRENT_RATIO_ASSET_FIELDS: tuple[str, ...] = (
    "inventory",
    "trade_receivables",
    "cash_and_bank",
    "other_current_assets",
)

_LOAN_TERM_DEPENDENT_METRICS: tuple[str, ...] = (
    "proposed_emi_inr",
    "dscr_bank_verified",
    "stressed_dscr_20pct_shock",
    "foir",
    "avg_balance_to_emi",
    "true_foir_with_shadow_debt",
)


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


def _assess_financial_document_quality(
    agent1_state: dict[str, Any],
    context: dict[str, Any],
    metrics: dict[str, Any],
    *,
    ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD,
) -> tuple[DocumentQualitySummary, list[AgentFindingDTO], list[str]]:
    """Evaluate document availability, completeness, OCR quality, and financial record sufficiency."""
    docs: list[dict[str, Any]] = agent1_state["docs"]
    gaps: list[dict[str, Any]] = agent1_state["gaps"]
    checklist: dict[str, Any] | None = agent1_state["checklist"]
    agent1_status: str = agent1_state["agent1_status"]

    available_doc_types: set[str] = set()
    low_ocr_docs: list[dict[str, Any]] = []
    needs_review_docs: list[str] = []
    duplicate_docs: list[str] = []
    evidence_refs: list[str] = []

    for doc in docs:
        raw_doc_ref = doc.get("evidence_id") or doc.get("document_id")
        doc_ref = str(raw_doc_ref).strip() if raw_doc_ref is not None else ""
        doc_label = doc_ref or str(doc.get("file_name") or doc.get("doc_type") or "DOC")
        doc_type = str(doc.get("doc_type") or "").upper()
        file_name = str(doc.get("file_name") or "").upper()
        status_upper = str(doc.get("processing_status", doc.get("status", ""))).strip().upper()
        is_dup = bool(doc.get("is_duplicate"))

        # Exclude MISSING placeholders and duplicate uploads from valid evidence_refs
        if (
            doc_ref
            and doc_ref.lower() != "none"
            and status_upper != "MISSING"
            and not is_dup
            and doc_ref not in evidence_refs
            and len(evidence_refs) < 10
        ):
            evidence_refs.append(doc_ref)

        if status_upper != "MISSING":
            search_blob = f"{doc_type} {file_name}"
            for canonical_type, keywords in _FINANCIAL_DOC_KEYWORDS.items():
                if any(kw in search_blob for kw in keywords):
                    available_doc_types.add(canonical_type)

        if status_upper == "NEEDS_REVIEW":
            needs_review_docs.append(doc_label)

        if bool(doc.get("is_duplicate")):
            duplicate_docs.append(doc_label)

        raw_ocr = doc.get("ocr_confidence")
        if raw_ocr is not None:
            ocr_val = float(raw_ocr)
            if ocr_val < ocr_confidence_threshold:
                low_ocr_docs.append(
                    {
                        "document_id": doc_label,
                        "doc_type": doc_type or "UNKNOWN",
                        "ocr_confidence": round(ocr_val, 4),
                    }
                )

    checklist_items = checklist.get("items") if isinstance(checklist, dict) else None
    checklist_verified = (
        agent1_status == AgentExecutionStatus.COMPLETED.value
        and isinstance(checklist_items, list)
        and len(checklist_items) > 0
    )

    if isinstance(checklist_items, list):
        missing_financial_docs = [
            str(item["doc_code"])
            for item in checklist_items
            if item.get("doc_code") in _FINANCIAL_CHECKLIST_CODES and item.get("status") == "MISSING"
        ]
    else:
        # Fallback checks document presence only; transaction sufficiency is tracked separately below.
        missing_financial_docs = [
            doc_code
            for doc_code in ("BANK_STATEMENT", "ITR", "FINANCIAL_STATEMENT")
            if doc_code not in available_doc_types
        ]

    is_financial_evidence_complete = bool(checklist_verified and len(missing_financial_docs) == 0)

    txns = context.get("transactions") or []
    gst_returns = context.get("gst_returns") or []
    itr_records = context.get("itr_records") or []
    financial_statements = context.get("financial_statements") or []
    bank_months_present = int(metrics.get("bank_months_present") or 0)

    transaction_data_availability: dict[str, Any] = {
        "transaction_count": len(txns),
        "bank_months_present": bank_months_present,
        "has_sufficient_bank_months_6m": bank_months_present >= 6,
        "gst_returns_count": len(gst_returns),
        "itr_records_count": len(itr_records),
        "financial_statements_count": len(financial_statements),
    }

    insufficient_financial_records: list[str] = []
    if len(txns) == 0:
        insufficient_financial_records.append("NO_BANK_TRANSACTIONS")
    elif bank_months_present < 6:
        insufficient_financial_records.append("BANK_TRANSACTIONS_LT_6M")
    if len(itr_records) < 2:
        insufficient_financial_records.append("ITR_RECORDS_LT_2Y")
    if len(financial_statements) < 2:
        insufficient_financial_records.append("FINANCIAL_STATEMENTS_LT_2Y")
    if len(gst_returns) == 0:
        insufficient_financial_records.append("NO_GST_RETURNS")

    open_evidence_gaps = sum(
        1 for g in gaps if str(g.get("status", "")).upper() in ("OPEN", "REQUESTED")
    )

    summary = DocumentQualitySummary(
        agent1_status=agent1_status,
        checklist_verified=checklist_verified,
        total_documents=len(docs),
        available_financial_doc_types=sorted(available_doc_types),
        missing_financial_docs=missing_financial_docs,
        insufficient_financial_records=insufficient_financial_records,
        transaction_data_availability=transaction_data_availability,
        low_ocr_docs=low_ocr_docs,
        needs_review_docs=needs_review_docs,
        duplicate_docs=duplicate_docs,
        open_evidence_gaps=open_evidence_gaps,
        agent1_a2a_message_types=[m.message_type for m in agent1_state["doc_messages"]],
        is_financial_evidence_complete=is_financial_evidence_complete,
    )

    findings: list[AgentFindingDTO] = []
    if missing_financial_docs:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="FINANCIAL_DOCUMENT_COMPLETENESS",
                severity=FindingSeverity.MEDIUM,
                title=f"{len(missing_financial_docs)} required financial document(s) missing",
                explanation=(
                    "Required financial documents were not confirmed as provided: "
                    f"{', '.join(missing_financial_docs)}."
                ),
                source_document_refs=missing_financial_docs[:5],
                recommended_action="Collect missing financial documents before final sanction.",
            )
        )

    if insufficient_financial_records:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="FINANCIAL_DATA_SUFFICIENCY",
                severity=FindingSeverity.MEDIUM if "NO_BANK_TRANSACTIONS" in insufficient_financial_records else FindingSeverity.LOW,
                title="Insufficient structured financial records for full underwriting coverage",
                explanation=(
                    f"Structured financial record gaps detected ({', '.join(insufficient_financial_records)}): "
                    f"bank_months_present={bank_months_present}, itr_records={len(itr_records)}, "
                    f"financial_statements={len(financial_statements)}, gst_returns={len(gst_returns)}."
                ),
                recommended_action="Verify structured bank, GST, ITR, and financial statement coverage.",
            )
        )

    if low_ocr_docs:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="OCR_QUALITY",
                severity=FindingSeverity.MEDIUM,
                title=f"{len(low_ocr_docs)} document(s) flagged for low OCR confidence",
                explanation=(
                    f"Documents below OCR confidence threshold {ocr_confidence_threshold:.2f} "
                    "may require manual verification of extracted figures."
                ),
                source_document_refs=[d["document_id"] for d in low_ocr_docs[:5]],
                recommended_action="Review low-OCR financial documents before relying on figures.",
            )
        )

    if needs_review_docs:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="DOCUMENT_REVIEW_REQUIRED",
                severity=FindingSeverity.MEDIUM,
                title=f"{len(needs_review_docs)} document(s) marked NEEDS_REVIEW",
                explanation="Uploaded documents marked NEEDS_REVIEW have unresolved extraction or type-match issues.",
                source_document_refs=needs_review_docs[:5],
                recommended_action="Resolve NEEDS_REVIEW document flags via Credit Officer inspection.",
            )
        )

    if duplicate_docs:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="DUPLICATE_DOCUMENT",
                severity=FindingSeverity.LOW,
                title=f"{len(duplicate_docs)} duplicate document(s) detected",
                explanation="Duplicate SHA-256 uploads were detected among case documents.",
                source_document_refs=duplicate_docs[:5],
                recommended_action="Confirm duplicate files do not represent missing period statements.",
            )
        )

    return summary, findings, evidence_refs


def _collect_extracted_document_data(
    agent1_state: dict[str, Any],
    blackboard: SharedCaseBlackboard | None,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Collect pre-extracted payloads or invoke pdf_extractor on stored financial files."""
    packages: list[ExtractedCaseDocumentPackage] = []
    for candidate in (
        blackboard.extracted_fields.get("extracted_package") if blackboard is not None else None,
        context.get("extracted_package"),
    ):
        if isinstance(candidate, ExtractedCaseDocumentPackage):
            packages.append(candidate)
        elif isinstance(candidate, dict):
            try:
                packages.append(ExtractedCaseDocumentPackage.model_validate(candidate))
            except Exception as exc:  # noqa: BLE001 - skip malformed optional package
                logger.debug("Skipping invalid ExtractedCaseDocumentPackage: %s", exc)

    raw_extractions: list[dict[str, Any]] = []
    seen_doc_keys: set[str] = set()

    def _add_extraction(
        ext: dict[str, Any],
        *,
        source_doc_id: str,
        doc_meta: dict[str, Any] | None = None,
    ) -> None:
        meta = doc_meta or {}
        dedup_key = f"{source_doc_id}:{ext.get('doc_type') or meta.get('doc_type') or ''}"
        if dedup_key in seen_doc_keys:
            return
        seen_doc_keys.add(dedup_key)

        merged = dict(ext)
        merged.setdefault("source_doc_id", source_doc_id)
        if "ocr_confidence" not in merged and meta.get("ocr_confidence") is not None:
            merged["ocr_confidence"] = meta.get("ocr_confidence")
        if "processing_status" not in merged and meta.get("processing_status") is not None:
            merged["processing_status"] = meta.get("processing_status")
        if "status" not in merged and meta.get("status") is not None:
            merged["status"] = meta.get("status")
        if "is_duplicate" not in merged:
            merged["is_duplicate"] = bool(meta.get("is_duplicate", False))
        raw_extractions.append(merged)

    for container in (
        blackboard.extracted_fields.get("document_extractions") if blackboard is not None else None,
        context.get("document_extractions"),
    ):
        if isinstance(container, list):
            for idx, item in enumerate(container):
                if isinstance(item, dict):
                    doc_id = str(item.get("source_doc_id") or item.get("document_id") or f"EXT_{idx + 1}")
                    _add_extraction(item, source_doc_id=doc_id)
        elif isinstance(container, dict):
            for doc_id, item in container.items():
                if isinstance(item, dict):
                    _add_extraction(item, source_doc_id=str(doc_id))

    for doc in agent1_state["docs"]:
        doc_id = str(doc.get("document_id") or doc.get("evidence_id") or doc.get("file_name") or "DOC")
        raw_doc_type = str(doc.get("doc_type") or "")
        canonical_type = _canonical_financial_doc_type(raw_doc_type, str(doc.get("file_name") or ""))

        inline_ext = doc.get("extraction")
        if isinstance(inline_ext, dict):
            _add_extraction(inline_ext, source_doc_id=doc_id, doc_meta=doc)
            continue

        if canonical_type not in _FINANCIAL_DOC_TYPES or bool(doc.get("is_duplicate")):
            continue

        storage_uri = doc.get("storage_uri")
        if not storage_uri:
            continue
        file_path = Path(str(storage_uri))
        if not file_path.is_file():
            continue

        extracted = extract_document_content(file_path=file_path, doc_type=canonical_type)
        _add_extraction(extracted, source_doc_id=doc_id, doc_meta=doc)

    return {"packages": packages, "extractions": raw_extractions}


def _evaluate_extraction_reliability(
    ext: dict[str, Any],
    *,
    ocr_confidence_threshold: float,
) -> tuple[bool, str | None, float | None]:
    """Return (is_reliable, rejection_reason, confidence_val). Missing confidence is NOT reliable."""
    if bool(ext.get("is_duplicate")):
        return False, "duplicate_document", _safe_float(ext.get("ocr_confidence"))
    if bool(ext.get("prompt_injection_detected")):
        return False, "prompt_injection_detected", _safe_float(ext.get("ocr_confidence"))
    if ext.get("doc_type_match") is False:
        return False, "doc_type_mismatch", _safe_float(ext.get("ocr_confidence"))

    status_upper = str(ext.get("processing_status", ext.get("status", ""))).strip().upper()
    if bool(ext.get("needs_manual_review")) or status_upper == "NEEDS_REVIEW":
        return False, "needs_manual_review", _safe_float(ext.get("ocr_confidence"))

    conf = _safe_float(ext.get("ocr_confidence"))
    if conf is None:
        return False, "ocr_confidence_missing", None
    if conf < ocr_confidence_threshold:
        return False, "low_ocr_confidence", conf
    return True, None, conf


def _normalize_and_merge_financial_inputs(
    adapted_context: dict[str, Any],
    collected: dict[str, Any],
    *,
    ocr_confidence_threshold: float,
    spec_sources_used: list[str] | None = None,
) -> dict[str, Any]:
    """Keep DB/adapted inputs primary and supplement only missing records with valid OCR/extracted data."""
    db_txns = list(adapted_context.get("transactions") or [])
    db_gst = list(adapted_context.get("gst_returns") or [])
    db_itr = list(adapted_context.get("itr_records") or [])
    db_fs = list(adapted_context.get("financial_statements") or [])

    merged_txns = [dict(t) for t in db_txns]
    merged_gst = [dict(g) for g in db_gst]
    merged_itr = [dict(i) for i in db_itr]
    merged_fs = [dict(f) for f in db_fs]

    spec_set = set(spec_sources_used or [])
    data_sources_used: list[str] = []
    if db_txns:
        data_sources_used.append(
            "input_bank_transactions" if "input_bank_transactions" in spec_set else "db_transactions"
        )
    if db_gst:
        data_sources_used.append(
            "input_gst_turnover" if "input_gst_turnover" in spec_set else "db_gst_returns"
        )
    if db_itr:
        data_sources_used.append(
            "input_itr_summary" if "input_itr_summary" in spec_set else "db_itr_records"
        )
    if db_fs:
        data_sources_used.append("db_financial_statements")

    supplemented_domains: set[str] = set()
    valid_extractions_used: list[str] = []
    untrusted_extractions: list[dict[str, Any]] = []
    evidence_lineage: dict[str, Any] = {}
    ocr_fs_supplemented = False

    seen_txn_ids: set[str] = {str(t["txn_id"]) for t in merged_txns if t.get("txn_id")}
    seen_txn_sigs: set[tuple[str, float, float, str]] = {
        (
            str(t.get("txn_date") or ""),
            round(float(t.get("credit") or 0.0), 2),
            round(float(t.get("debit") or 0.0), 2),
            str(t.get("counterparty") or "").strip().lower(),
        )
        for t in merged_txns
    }
    seen_gst_periods: set[str] = {
        _normalize_period_key(g.get("tax_period")) for g in merged_gst if g.get("tax_period")
    }
    seen_itr_years: set[str] = {
        _normalize_period_key(i.get("financial_year")) for i in merged_itr if i.get("financial_year")
    }
    seen_fs_years: set[str] = {
        _normalize_period_key(f.get("financial_year")) for f in merged_fs if f.get("financial_year")
    }

    def _add_txn(raw_txn: dict[str, Any], source_tag: str) -> None:
        txn_date = str(raw_txn.get("txn_date") or "").strip()
        if not txn_date:
            return
        credit = float(
            raw_txn["credit_amount"] if "credit_amount" in raw_txn else (raw_txn.get("credit") or 0.0)
        )
        debit = float(
            raw_txn["debit_amount"] if "debit_amount" in raw_txn else (raw_txn.get("debit") or 0.0)
        )
        narration = str(
            raw_txn["raw_narration"] if "raw_narration" in raw_txn else (raw_txn.get("narration") or "")
        )
        counterparty = str(
            raw_txn["cleaned_counterparty_name"]
            if "cleaned_counterparty_name" in raw_txn
            else (raw_txn.get("counterparty") or "")
        )
        balance = raw_txn["running_balance"] if "running_balance" in raw_txn else raw_txn.get("balance")
        txn_category = (
            raw_txn.get("obligation_or_exception_tag")
            or raw_txn.get("inflow_purity_tag")
            or raw_txn.get("txn_category")
        )
        is_bounce = (
            1
            if "BOUNCE" in str(txn_category or "").upper() or "RETURN" in str(txn_category or "").upper()
            else int(raw_txn.get("is_cheque_return") or 0)
        )
        txn_id = str(raw_txn.get("txn_id") or "")
        sig = (txn_date, round(credit, 2), round(debit, 2), counterparty.strip().lower())
        if (txn_id and txn_id in seen_txn_ids) or sig in seen_txn_sigs:
            return
        if txn_id:
            seen_txn_ids.add(txn_id)
        seen_txn_sigs.add(sig)
        merged_txns.append(
            {
                "txn_id": txn_id or f"OCR_TXN_{len(merged_txns) + 1}",
                "txn_date": txn_date,
                "credit": credit,
                "debit": debit,
                "balance": balance,
                "txn_category": txn_category,
                "narration": narration,
                "counterparty": counterparty,
                "is_cheque_return": is_bounce,
                "_source_origin": "ocr_extraction",
                "_from_ocr": True,
            }
        )
        supplemented_domains.add("transactions")
        if source_tag not in data_sources_used:
            data_sources_used.append(source_tag)

    # 1. Process typed ExtractedCaseDocumentPackage inputs if present
    for pkg in collected["packages"]:
        pkg_lineage = pkg.field_lineage or {}
        pkg_confs = [ptr.confidence_score for ptr in pkg_lineage.values()]
        pkg_conf = _safe_float(pkg.metadata.get("ocr_confidence"))
        if pkg_conf is None and pkg_confs:
            pkg_conf = min(pkg_confs)

        if pkg_conf is None or pkg_conf < ocr_confidence_threshold:
            untrusted_extractions.append(
                {
                    "source_doc_id": f"PACKAGE:{pkg.case_id}",
                    "doc_type": "EXTRACTED_PACKAGE",
                    "reason": "ocr_confidence_missing" if pkg_conf is None else "low_ocr_confidence",
                    "ocr_confidence": round(pkg_conf, 4) if pkg_conf is not None else None,
                }
            )
            continue

        valid_extractions_used.append(f"PACKAGE:{pkg.case_id}")
        for k, ptr in pkg_lineage.items():
            ptr_dict = ptr.model_dump()
            ptr_dict["verification_level"] = "FIELD_EXTRACTION"
            ptr_dict["content_extracted"] = True
            evidence_lineage[k] = ptr_dict

        for txn in pkg.bank_statement.transactions:
            _add_txn(txn.model_dump(), "ocr_transactions")
            if txn.lineage is not None:
                txn_ptr = txn.lineage.model_dump()
                txn_ptr["verification_level"] = "FIELD_EXTRACTION"
                txn_ptr["content_extracted"] = True
                evidence_lineage[f"bank_transaction.{txn.txn_id}"] = txn_ptr

        for gst in pkg.gst_returns:
            period_raw = gst.return_month
            period_key = _normalize_period_key(period_raw)
            if period_raw:
                if period_key in seen_gst_periods:
                    continue
                seen_gst_periods.add(period_key)
            elif db_gst or merged_gst:
                continue
            gst_row: dict[str, Any] = {"tax_period": period_raw or "OCR_EXTRACTED"}
            if gst.taxable_outward_supplies is not None:
                gst_row["gstr3b_outward_taxable_value"] = gst.taxable_outward_supplies
            if gst.b2b_sales_value is not None:
                gst_row["gstr1_outward_taxable_value"] = gst.b2b_sales_value
            if gst.eligible_itc_amount is not None:
                gst_row["itc_available_gstr2b"] = gst.eligible_itc_amount
            if gst.filing_delay_days is not None:
                gst_row["delay_days"] = gst.filing_delay_days
            merged_gst.append(gst_row)
            supplemented_domains.add("gst_returns")
            if "ocr_gst_returns" not in data_sources_used:
                data_sources_used.append("ocr_gst_returns")

        for itr in pkg.itr_financials:
            fy_raw = itr.assessment_year
            fy_key = _normalize_period_key(fy_raw)
            if fy_raw:
                if fy_key in seen_itr_years:
                    continue
                seen_itr_years.add(fy_key)
            elif db_itr or merged_itr:
                continue
            if itr.gross_revenue_from_operations is not None:
                merged_itr.append(
                    {
                        "financial_year": fy_raw or "OCR_EXTRACTED",
                        "gross_receipts": itr.gross_revenue_from_operations,
                    }
                )
                supplemented_domains.add("itr_records")
                if "ocr_itr_records" not in data_sources_used:
                    data_sources_used.append("ocr_itr_records")

            if any(
                v is not None
                for v in (itr.gross_revenue_from_operations, itr.ebitda, itr.tangible_net_worth)
            ):
                if fy_raw:
                    if fy_key in seen_fs_years:
                        continue
                    seen_fs_years.add(fy_key)
                elif db_fs or merged_fs:
                    continue
                fs_row: dict[str, Any] = {
                    "financial_year": fy_raw or "OCR_EXTRACTED",
                    "_from_ocr": True,
                }
                if itr.gross_revenue_from_operations is not None:
                    fs_row["revenue"] = itr.gross_revenue_from_operations
                if itr.ebitda is not None:
                    fs_row["ebitda"] = itr.ebitda
                if itr.tangible_net_worth is not None:
                    fs_row["net_worth"] = itr.tangible_net_worth
                merged_fs.append(fs_row)
                ocr_fs_supplemented = True
                supplemented_domains.add("financial_statements")
                if "ocr_financial_statements" not in data_sources_used:
                    data_sources_used.append("ocr_financial_statements")

    # 2. Process pdf_extractor outputs
    sorted_extractions = sorted(
        collected["extractions"],
        key=lambda e: _safe_float(e.get("ocr_confidence")) or -1.0,
        reverse=True,
    )

    for ext in sorted_extractions:
        source_doc_id = str(ext.get("source_doc_id") or "DOC")
        doc_type = _canonical_financial_doc_type(str(ext.get("doc_type") or "")) or str(
            ext.get("doc_type") or "UNKNOWN"
        )
        is_reliable, rejection_reason, conf = _evaluate_extraction_reliability(
            ext, ocr_confidence_threshold=ocr_confidence_threshold
        )

        raw_lineage = ext.get("field_lineage")
        if isinstance(raw_lineage, dict):
            for field_name, ptr in raw_lineage.items():
                if isinstance(ptr, dict):
                    ptr_copy = dict(ptr)
                    orig_src = str(ptr_copy.get("source_doc_id") or "").strip()
                    if orig_src and orig_src != source_doc_id:
                        ptr_copy["source_file_name"] = orig_src
                    ptr_copy["source_doc_id"] = source_doc_id
                    ptr_copy["verification_level"] = "FIELD_EXTRACTION"
                    ptr_copy["content_extracted"] = True
                    evidence_lineage[f"{source_doc_id}.{field_name}"] = ptr_copy

        if not is_reliable:
            untrusted_extractions.append(
                {
                    "source_doc_id": source_doc_id,
                    "doc_type": doc_type,
                    "reason": rejection_reason,
                    "ocr_confidence": round(conf, 4) if conf is not None else None,
                    "review_reason": ext.get("review_reason"),
                }
            )
            continue

        evidence_lineage.setdefault(
            f"{source_doc_id}._extraction_provenance",
            {
                "source_doc_id": source_doc_id,
                "doc_type": doc_type,
                "ocr_engine": ext.get("ocr_engine"),
                "doc_type_match": ext.get("doc_type_match"),
                "confidence_score": round(conf, 4) if conf is not None else None,
                "verification_level": "EXTRACTION_PROVENANCE",
                "content_extracted": True,
            },
        )
        valid_extractions_used.append(source_doc_id)
        sf = ext.get("structured_fields") if isinstance(ext.get("structured_fields"), dict) else {}
        periods = ext.get("reporting_periods") if isinstance(ext.get("reporting_periods"), list) else []
        ay_list = sf.get("assessment_years") if isinstance(sf.get("assessment_years"), list) else []

        if isinstance(ext.get("transactions"), list):
            for txn in ext["transactions"]:
                if isinstance(txn, dict):
                    _add_txn(txn, "ocr_transactions")

        if doc_type == "GST_RETURN":
            turnover = _safe_float(sf.get("turnover_or_receipts_inr"))
            itc_avail = _safe_float(sf.get("itc_available_gstr2b"))
            itc_claimed = _safe_float(sf.get("itc_claimed_gstr3b"))
            gstr1_val = _safe_float(sf.get("gstr1_outward_taxable_value"))
            gstr3b_val = _safe_float(sf.get("gstr3b_outward_taxable_value"))
            if gstr3b_val is None:
                gstr3b_val = turnover
            period_raw = str(periods[0]).strip() if periods else None
            period_key = _normalize_period_key(period_raw)

            can_add_gst = (
                any(v is not None for v in (gstr1_val, gstr3b_val, itc_avail, itc_claimed))
                and ((period_raw and period_key not in seen_gst_periods) or (not period_raw and not db_gst and not merged_gst))
            )
            if can_add_gst:
                if period_raw:
                    seen_gst_periods.add(period_key)
                gst_row = {"tax_period": period_raw or "OCR_EXTRACTED"}
                if gstr1_val is not None:
                    gst_row["gstr1_outward_taxable_value"] = gstr1_val
                if gstr3b_val is not None:
                    gst_row["gstr3b_outward_taxable_value"] = gstr3b_val
                if itc_avail is not None:
                    gst_row["itc_available_gstr2b"] = itc_avail
                if itc_claimed is not None:
                    gst_row["itc_claimed_gstr3b"] = itc_claimed
                merged_gst.append(gst_row)
                supplemented_domains.add("gst_returns")
                if "ocr_gst_returns" not in data_sources_used:
                    data_sources_used.append("ocr_gst_returns")

        elif doc_type == "ITR":
            gross_receipts = _safe_float(sf.get("turnover_or_receipts_inr"))
            fy_raw = str(ay_list[0]).strip() if ay_list else (str(periods[0]).strip() if periods else None)
            fy_key = _normalize_period_key(fy_raw)
            can_add_itr = (
                gross_receipts is not None
                and ((fy_raw and fy_key not in seen_itr_years) or (not fy_raw and not db_itr and not merged_itr))
            )
            if can_add_itr:
                if fy_raw:
                    seen_itr_years.add(fy_key)
                merged_itr.append(
                    {
                        "financial_year": fy_raw or "OCR_EXTRACTED",
                        "gross_receipts": gross_receipts,
                    }
                )
                supplemented_domains.add("itr_records")
                if "ocr_itr_records" not in data_sources_used:
                    data_sources_used.append("ocr_itr_records")

        elif doc_type == "FINANCIAL_STATEMENT":
            revenue = _safe_float(sf.get("turnover_or_receipts_inr"))
            ebitda = _safe_float(sf.get("ebitda_inr"))
            net_worth = _safe_float(sf.get("net_worth_inr"))
            fy_raw = str(periods[0]).strip() if periods else (str(ay_list[0]).strip() if ay_list else None)
            fy_key = _normalize_period_key(fy_raw)

            explicit_bs_fields = {
                k: _safe_float(sf[k])
                for k in (*_OUTSIDE_LIABILITY_FIELDS, *_CURRENT_RATIO_ASSET_FIELDS)
                if k in sf and _safe_float(sf[k]) is not None
            }
            can_add_fs = (
                (any(v is not None for v in (revenue, ebitda, net_worth)) or bool(explicit_bs_fields))
                and ((fy_raw and fy_key not in seen_fs_years) or (not fy_raw and not db_fs and not merged_fs))
            )
            if can_add_fs:
                if fy_raw:
                    seen_fs_years.add(fy_key)
                fs_row = {
                    "financial_year": fy_raw or "OCR_EXTRACTED",
                    "_from_ocr": True,
                }
                if revenue is not None:
                    fs_row["revenue"] = revenue
                if ebitda is not None:
                    fs_row["ebitda"] = ebitda
                if net_worth is not None:
                    fs_row["net_worth"] = net_worth
                fs_row.update(explicit_bs_fields)
                merged_fs.append(fs_row)
                ocr_fs_supplemented = True
                supplemented_domains.add("financial_statements")
                if "ocr_financial_statements" not in data_sources_used:
                    data_sources_used.append("ocr_financial_statements")

    return {
        "transactions": merged_txns,
        "gst_returns": merged_gst,
        "itr_records": merged_itr,
        "financial_statements": merged_fs,
        "data_sources_used": data_sources_used,
        "supplemented_domains": sorted(supplemented_domains),
        "valid_extractions_used": valid_extractions_used,
        "untrusted_extractions": untrusted_extractions,
        "evidence_lineage": evidence_lineage,
        "ocr_fs_supplemented": ocr_fs_supplemented,
    }


def _apply_incomplete_ratio_guards(
    metrics: dict[str, Any],
    merged_inputs: dict[str, Any],
) -> tuple[list[str], list[AgentFindingDTO]]:
    """Prevent missing liability/debt components on OCR-supplemented FS from reading as zero."""
    if not merged_inputs.get("ocr_fs_supplemented"):
        return [], []

    fs_list: list[dict[str, Any]] = merged_inputs["financial_statements"]
    if not fs_list:
        return [], []

    sorted_fs = sorted(fs_list, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_fs = sorted_fs[0]
    if not latest_fs.get("_from_ocr"):
        return [], []

    incomplete_ratios: list[str] = []
    has_any_outside_liab = any(
        k in latest_fs and latest_fs[k] is not None for k in _OUTSIDE_LIABILITY_FIELDS
    )
    has_any_debt_category = any(
        k in latest_fs and latest_fs[k] is not None for k in _DEBT_CATEGORY_FIELDS
    )
    has_curr_liab = any(
        k in latest_fs and latest_fs[k] is not None for k in _CURRENT_RATIO_LIAB_FIELDS
    )
    has_curr_assets = any(
        k in latest_fs and latest_fs[k] is not None for k in _CURRENT_RATIO_ASSET_FIELDS
    )

    if not has_any_outside_liab:
        metrics["tol_tnw"] = None
        incomplete_ratios.append("tol_tnw")

    if not (has_curr_liab and has_curr_assets):
        metrics["current_ratio"] = None
        incomplete_ratios.append("current_ratio")

    if not has_any_debt_category and metrics.get("undisclosed_liab_pct") is not None:
        metrics["undisclosed_liab_pct"] = None
        incomplete_ratios.append("undisclosed_liab_pct")

    findings: list[AgentFindingDTO] = []
    if incomplete_ratios:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="INCOMPLETE_BALANCE_SHEET_COMPONENTS",
                severity=FindingSeverity.LOW,
                title="Balance-sheet liability/working-capital ratios marked unavailable",
                explanation=(
                    "OCR-extracted financial statement lacked explicit liability or current-asset "
                    f"components; ratios marked unavailable rather than assuming zero: {', '.join(incomplete_ratios)}."
                ),
                recommended_action="Collect detailed audited Balance Sheet schedules to compute leverage and liquidity ratios.",
            )
        )
    return incomplete_ratios, findings


def _apply_missing_loan_terms_guard(
    metrics: dict[str, Any],
    spec_meta: dict[str, Any],
) -> tuple[list[str], list[AgentFindingDTO]]:
    """Prevent assumed 11% rate or 36-month tenure from producing misleading EMI/DSCR values."""
    missing_rate = spec_meta["explicit_rate_pct"] is None or spec_meta["explicit_rate_pct"] <= 0
    missing_tenure = spec_meta["explicit_tenure_months"] is None or spec_meta["explicit_tenure_months"] <= 0
    missing_amount = spec_meta["explicit_amount"] is None or spec_meta["explicit_amount"] <= 0

    if not (missing_rate or missing_tenure or missing_amount):
        return [], []

    for metric_key in _LOAN_TERM_DEPENDENT_METRICS:
        if metric_key in metrics:
            metrics[metric_key] = None

    missing_parts: list[str] = []
    if missing_amount:
        missing_parts.append("requested_amount")
    if missing_rate:
        missing_parts.append("interest_rate_pct")
    if missing_tenure:
        missing_parts.append("tenure_months")

    finding = AgentFindingDTO(
        finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
        agent_name="cashflow_agent",
        category="MISSING_LOAN_TERMS",
        severity=FindingSeverity.MEDIUM,
        title="Proposed EMI and DSCR metrics marked unavailable due to missing loan terms",
        explanation=(
            f"Loan terms unavailable ({', '.join(missing_parts)}); "
            "refusing to assume default 11.0% interest rate or 36-month tenure."
        ),
        recommended_action="Supply explicit requested loan amount, annual interest rate, and tenure months.",
    )
    return list(_LOAN_TERM_DEPENDENT_METRICS), [finding]


def _apply_non_positive_ebitda_guard(
    metrics: dict[str, Any],
    clean_fs: list[dict[str, Any]],
) -> tuple[float | None, list[AgentFindingDTO]]:
    """Preserve audited EBITDA and prevent the 14% proxy from producing falsely positive DSCR when EBITDA <= 0."""
    sorted_fs = sorted(clean_fs, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_fs_ebitda = _safe_float(sorted_fs[0].get("ebitda")) if sorted_fs else None
    if latest_fs_ebitda is None or latest_fs_ebitda > 0:
        return latest_fs_ebitda, []

    # calculator.py uses pure_monthly_credit * 0.14 whenever ebitda <= 0; invalidate that proxy.
    proposed_emi = metrics.get("proposed_emi_inr")
    existing_emi = metrics.get("monthly_existing_emi_inr") or 0.0
    if (
        latest_fs_ebitda == 0.0
        and proposed_emi is not None
        and (float(proposed_emi) + float(existing_emi)) > 0
    ):
        if metrics.get("dscr_bank_verified") is not None:
            metrics["dscr_bank_verified"] = 0.0
        if metrics.get("stressed_dscr_20pct_shock") is not None:
            metrics["stressed_dscr_20pct_shock"] = 0.0
    else:
        metrics["dscr_bank_verified"] = None
        metrics["stressed_dscr_20pct_shock"] = None

    finding = AgentFindingDTO(
        finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
        agent_name="cashflow_agent",
        category="NON_POSITIVE_EBITDA",
        severity=FindingSeverity.HIGH,
        title="Audited EBITDA is zero or negative; 14% bank-credit proxy disabled",
        explanation=(
            f"Latest financial statement reports audited EBITDA of INR {latest_fs_ebitda:,.2f}. "
            "Disabled the 14% operating-credit proxy so repayment capacity is not overstated."
        ),
        recommended_action="Require turnaround evidence or collateralized restructuring; do not underwrite on positive credit-proxy cash flow.",
    )
    return latest_fs_ebitda, [finding]


def _reconcile_existing_debt(
    *,
    spec_meta: dict[str, Any],
    metrics: dict[str, Any],
    txns: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[str], list[AgentFindingDTO]]:
    """Keep bank-observed, borrower-declared, and conservative effective debt service distinct."""
    bank_months_present = int(metrics.get("bank_months_present") or 0)
    raw_bank_emi = _safe_float(metrics.get("monthly_existing_emi_inr"))
    if txns and (bank_months_present >= 6 or (raw_bank_emi is not None and raw_bank_emi > 0)):
        bank_observed: float | None = round(raw_bank_emi or 0.0, 2)
    else:
        bank_observed = None

    raw_declared = spec_meta.get("explicit_existing_monthly_debt_service")
    declared: float | None = round(float(raw_declared), 2) if raw_declared is not None else None

    flags: list[str] = []
    findings: list[AgentFindingDTO] = []

    if bank_observed is not None and declared is not None:
        effective = round(max(bank_observed, declared), 2)
        if bank_observed == 0.0 and declared > 0.0:
            basis = "DECLARED_ONLY_UNVERIFIED_IN_BANK"
            flags.append("Borrower-declared monthly debt not observed in bank EMI debits")
            findings.append(
                AgentFindingDTO(
                    finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                    agent_name="cashflow_agent",
                    category="EXISTING_DEBT_UNOBSERVED_IN_BANK",
                    severity=FindingSeverity.MEDIUM,
                    title="Declared monthly debt repayments not observed in bank EMI debits",
                    explanation=(
                        f"Borrower declared INR {declared:,.2f}/month in existing debt repayments while "
                        "bank-observed EMI debits are INR 0.00/month. Conservative DSCR uses declared obligations; "
                        "bank-verified DSCR reflects bank-observed debits only."
                    ),
                    recommended_action="Verify repayment source account or NACH mandates for declared existing debt.",
                )
            )
        else:
            denom = max(bank_observed, declared, 1.0)
            if abs(declared - bank_observed) / denom > 0.10:
                basis = "DECLARED_AND_BANK_MISMATCH"
                flags.append(
                    f"Existing debt mismatch: bank-observed INR {bank_observed:,.2f} vs declared INR {declared:,.2f}"
                )
                findings.append(
                    AgentFindingDTO(
                        finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                        agent_name="cashflow_agent",
                        category="EXISTING_DEBT_MISMATCH",
                        severity=FindingSeverity.MEDIUM,
                        title="Bank-observed EMI differs from borrower-declared monthly repayments",
                        explanation=(
                            f"Bank-observed EMI (INR {bank_observed:,.2f}/mo) differs from declared monthly repayments "
                            f"(INR {declared:,.2f}/mo); conservative effective debt service set to INR {effective:,.2f}/mo."
                        ),
                        recommended_action="Reconcile bureau obligation schedule against bank statement EMI debits.",
                    )
                )
            else:
                basis = "DECLARED_AND_BANK_RECONCILED"
    elif declared is not None:
        effective = declared
        basis = "DECLARED_ONLY_UNVERIFIED_IN_BANK"
        if declared > 0.0:
            flags.append("Borrower-declared monthly debt not verified against 6-month bank statement")
    elif bank_observed is not None:
        effective = bank_observed
        basis = "BANK_OBSERVED_ONLY"
    else:
        effective = None
        basis = "UNAVAILABLE"

    return (
        {
            "bank_observed_monthly_emi": bank_observed,
            "declared_monthly_repayments": declared,
            "effective_monthly_debt_service": effective,
            "debt_service_basis": basis,
        },
        flags,
        findings,
    )


def _reconcile_ocr_vs_database(
    context: dict[str, Any],
    collected: dict[str, Any],
    merged_inputs: dict[str, Any],
    *,
    ocr_confidence_threshold: float,
) -> tuple[OcrReconciliationSummary, list[AgentFindingDTO]]:
    """Compare valid OCR-extracted values against primary DB records and emit reconciliation findings."""
    db_txns = list(context.get("transactions") or [])
    db_gst = list(context.get("gst_returns") or [])
    db_itr = list(context.get("itr_records") or [])
    db_fs = list(context.get("financial_statements") or [])

    sorted_db_fs = sorted(db_fs, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_db_fs = sorted_db_fs[0] if sorted_db_fs else None

    sorted_db_itr = sorted(db_itr, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_db_itr = sorted_db_itr[0] if sorted_db_itr else None

    db_gstr3b_total = sum(float(g.get("gstr3b_outward_taxable_value") or 0.0) for g in db_gst) if db_gst else None
    db_last_balance = None
    if db_txns:
        for t in reversed(db_txns):
            if t.get("balance") is not None:
                db_last_balance = float(t["balance"])
                break

    discrepancies: list[OcrDiscrepancyItem] = []

    def _compare(
        *,
        field: str,
        doc_type: str,
        source_doc_id: str,
        ocr_val: float | None,
        db_val: float | None,
        confidence_score: float | None,
        page_number: int = 1,
    ) -> None:
        if ocr_val is None or db_val is None:
            return
        denom = max(abs(db_val), abs(ocr_val), 1.0)
        variance_pct = round(abs(ocr_val - db_val) / denom, 4)
        if variance_pct > _OCR_RECONCILIATION_TOLERANCE_PCT:
            discrepancies.append(
                OcrDiscrepancyItem(
                    field=field,
                    doc_type=doc_type,
                    source_doc_id=source_doc_id,
                    page_number=page_number,
                    confidence_score=round(confidence_score, 4) if confidence_score is not None else None,
                    ocr_value=round(ocr_val, 2),
                    db_value=round(db_val, 2),
                    variance_pct=variance_pct,
                )
            )

    for ext in collected["extractions"]:
        is_reliable, _, conf = _evaluate_extraction_reliability(
            ext, ocr_confidence_threshold=ocr_confidence_threshold
        )
        if not is_reliable:
            continue
        source_doc_id = str(ext.get("source_doc_id") or "DOC")
        doc_type = _canonical_financial_doc_type(str(ext.get("doc_type") or "")) or str(
            ext.get("doc_type") or "UNKNOWN"
        )
        sf = ext.get("structured_fields") if isinstance(ext.get("structured_fields"), dict) else {}
        raw_lineage = ext.get("field_lineage") if isinstance(ext.get("field_lineage"), dict) else {}

        def _page_for(key: str, lineage_map: dict[str, Any] = raw_lineage) -> int:
            ptr = lineage_map.get(key)
            return int(ptr.get("page_number", 1)) if isinstance(ptr, dict) else 1

        if doc_type == "FINANCIAL_STATEMENT" and latest_db_fs is not None:
            _compare(
                field="fs_revenue_inr",
                doc_type=doc_type,
                source_doc_id=source_doc_id,
                ocr_val=_safe_float(sf.get("turnover_or_receipts_inr")),
                db_val=_safe_float(latest_db_fs.get("revenue")),
                confidence_score=conf,
                page_number=_page_for("turnover_or_receipts_inr"),
            )
            _compare(
                field="ebitda_inr",
                doc_type=doc_type,
                source_doc_id=source_doc_id,
                ocr_val=_safe_float(sf.get("ebitda_inr")),
                db_val=_safe_float(latest_db_fs.get("ebitda")),
                confidence_score=conf,
                page_number=_page_for("ebitda_inr"),
            )
            _compare(
                field="net_worth_inr",
                doc_type=doc_type,
                source_doc_id=source_doc_id,
                ocr_val=_safe_float(sf.get("net_worth_inr")),
                db_val=_safe_float(latest_db_fs.get("net_worth")),
                confidence_score=conf,
                page_number=_page_for("net_worth_inr"),
            )
        elif doc_type == "ITR" and latest_db_itr is not None:
            _compare(
                field="itr_gross_receipts_inr",
                doc_type=doc_type,
                source_doc_id=source_doc_id,
                ocr_val=_safe_float(sf.get("turnover_or_receipts_inr")),
                db_val=_safe_float(latest_db_itr.get("gross_receipts")),
                confidence_score=conf,
                page_number=_page_for("turnover_or_receipts_inr"),
            )
        elif doc_type == "GST_RETURN" and db_gstr3b_total is not None:
            _compare(
                field="gst_turnover_inr",
                doc_type=doc_type,
                source_doc_id=source_doc_id,
                ocr_val=_safe_float(sf.get("turnover_or_receipts_inr")),
                db_val=db_gstr3b_total,
                confidence_score=conf,
                page_number=_page_for("turnover_or_receipts_inr"),
            )
        elif doc_type == "BANK_STATEMENT" and db_last_balance is not None:
            _compare(
                field="closing_balance_inr",
                doc_type=doc_type,
                source_doc_id=source_doc_id,
                ocr_val=_safe_float(sf.get("closing_balance_inr")),
                db_val=db_last_balance,
                confidence_score=conf,
                page_number=_page_for("closing_balance_inr"),
            )

    findings: list[AgentFindingDTO] = []
    if discrepancies:
        max_var = max((d.variance_pct or 0.0) for d in discrepancies)
        refs = list(dict.fromkeys(d.source_doc_id for d in discrepancies))[:5]
        desc_parts = [
            f"{d.field} ({d.source_doc_id}: OCR={d.ocr_value}, DB={d.db_value}, var={round((d.variance_pct or 0.0) * 100, 1)}%)"
            for d in discrepancies[:4]
        ]
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="OCR_DB_RECONCILIATION_MISMATCH",
                severity=FindingSeverity.HIGH if max_var > 0.25 else FindingSeverity.MEDIUM,
                title=f"{len(discrepancies)} OCR-versus-database financial discrepancy(ies) detected",
                explanation=f"Discrepancies between OCR-extracted documents and database records: {'; '.join(desc_parts)}.",
                source_document_refs=refs,
                recommended_action="Reconcile uploaded PDF/OCR financial figures against database records before approval.",
            )
        )

    missing_conf_docs = [
        u for u in merged_inputs["untrusted_extractions"] if u.get("reason") == "ocr_confidence_missing"
    ]
    if missing_conf_docs:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="OCR_CONFIDENCE_MISSING",
                severity=FindingSeverity.MEDIUM,
                title=f"{len(missing_conf_docs)} extracted document(s) missing OCR confidence",
                explanation="Extractions without an OCR confidence score are excluded from financial supplementation and require manual verification.",
                source_document_refs=[str(u["source_doc_id"]) for u in missing_conf_docs[:5]],
                recommended_action="Verify extraction confidence or manually review the affected documents.",
            )
        )

    summary = OcrReconciliationSummary(
        ocr_confidence_threshold=ocr_confidence_threshold,
        extracted_docs_inspected=len(collected["packages"]) + len(collected["extractions"]),
        valid_extractions_used=merged_inputs["valid_extractions_used"],
        untrusted_or_skipped_extractions=merged_inputs["untrusted_extractions"],
        supplemented_domains=merged_inputs["supplemented_domains"],
        incomplete_or_unavailable_ratios=[],
        discrepancies=discrepancies,
    )
    return summary, findings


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


@dataclass
class _CashFlowReasoningOutput:
    report: CashFlowNarrativeReport
    narrative: str
    provider: str
    model: str
    fallback_used: bool
    fallback_reason: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0


def build_cashflow_agent(
    settings: PlatformSettings | None = None,
    *,
    model: Any | None = None,
) -> Agent:
    """Build the native Agno ``Agent`` for Cash-Flow Analysis (mirrors `doc_verify`)."""
    cfg = resolve_platform_settings(settings)
    if model is None:
        model, _, _ = build_agno_model(cfg)
    return Agent(
        name=CASHFLOW_AGENT_NAME,
        role=CASHFLOW_AGENT_ROLE,
        model=model,
        tools=[CashFlowToolkit()],
        instructions=CASHFLOW_AGENT_INSTRUCTIONS,
        pre_hooks=default_agent_guardrails(raise_on_injection=False),
        output_schema=CashFlowNarrativeReport,
        markdown=False,
        telemetry=False,
    )


def _build_cashflow_fallback_report(
    summary: str,
    flags: list[str],
    reason: str,
) -> CashFlowNarrativeReport:
    return CashFlowNarrativeReport(
        executive_summary=summary,
        data_quality_notes=list(flags),
        fallback_reason=reason,
    )


def _coerce_cashflow_report(
    raw: Any,
    summary: str,
    flags: list[str],
) -> CashFlowNarrativeReport:
    if isinstance(raw, CashFlowNarrativeReport):
        return raw
    if isinstance(raw, dict):
        return CashFlowNarrativeReport.model_validate(raw)
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1] if lines and lines[-1].startswith("```") else lines[1:])
        try:
            return CashFlowNarrativeReport.model_validate(json.loads(text.strip()))
        except Exception as exc:  # noqa: BLE001 - wrap non-JSON narrative cleanly
            logger.debug("Using raw text fallback for CashFlowNarrativeReport: %s", exc)
            return CashFlowNarrativeReport(
                executive_summary=text or summary,
                data_quality_notes=list(flags),
            )
    return _build_cashflow_fallback_report(summary, flags, reason="unparseable_llm_output")


async def _run_cashflow_reasoning_agent(
    *,
    settings: PlatformSettings,
    application_id: str,
    det_summary: str,
    metrics: dict[str, Any],
    flags: list[str],
) -> _CashFlowReasoningOutput:
    def _fallback_factory() -> tuple[str, Any]:
        rep = _build_cashflow_fallback_report(det_summary, flags, reason="deterministic_fallback")
        return rep.model_dump_json(), rep

    model, is_fb, fb_reason = build_agno_model(settings, fallback_factory=_fallback_factory)
    provider = str(getattr(model, "provider", None) or settings.llm_primary_provider)
    model_id = str(getattr(model, "id", None) or settings.llm_primary_model)

    if isinstance(model, DeterministicFallbackModel):
        return _CashFlowReasoningOutput(
            report=_build_cashflow_fallback_report(
                det_summary,
                flags,
                reason=fb_reason or "deterministic_only",
            ),
            narrative=det_summary,
            provider=provider,
            model=model_id,
            fallback_used=is_fb,
            fallback_reason=fb_reason,
            tokens_in=max(1, len(det_summary.split())),
            tokens_out=max(1, len(det_summary.split())),
        )

    agent = build_cashflow_agent(settings, model=model)
    safe_metrics = json.loads(mask_pii(json.dumps(metrics, default=str)))
    payload = {
        "application_id": application_id,
        "locked_financial_metrics": safe_metrics,
        "data_quality_flags": flags,
        "deterministic_summary": mask_pii(det_summary),
    }
    prompt = (
        f"{CASHFLOW_SYSTEM_PROMPT}\n"
        "Do NOT alter any computed ratios, EMIs, DSCRs, FOIRs, or fabricate missing values.\n\n"
        f"{wrap_untrusted_payload(payload)}"
    )
    try:
        run_out = await asyncio.wait_for(agent.arun(prompt), timeout=settings.llm_timeout_seconds)
        report = _coerce_cashflow_report(getattr(run_out, "content", None), det_summary, flags)
        return _CashFlowReasoningOutput(
            report=report,
            narrative=report.executive_summary or det_summary,
            provider=provider,
            model=model_id,
            fallback_used=False,
            tokens_in=max(1, len(prompt.split())),
            tokens_out=max(1, len((report.executive_summary or det_summary).split())),
        )
    except Exception as exc:  # noqa: BLE001 - explicit logged fallback
        reason = f"agno_cashflow_run_failed: {type(exc).__name__}"
        logger.warning("CashFlow Agno reasoning fell back (%s)", reason)
        return _CashFlowReasoningOutput(
            report=_build_cashflow_fallback_report(det_summary, flags, reason=reason),
            narrative=det_summary,
            provider="deterministic_only",
            model=DeterministicFallbackModel().id,
            fallback_used=True,
            fallback_reason=reason,
            tokens_in=max(1, len(prompt.split())),
            tokens_out=max(1, len(det_summary.split())),
        )


@dataclass
class _CashFlowWorkflowState:
    verified: dict[str, Any] | None = None
    metrics_hash: str = ""
    det_summary: str = ""
    prompt_injection_flags: list[str] = field(default_factory=list)
    reasoning: _CashFlowReasoningOutput | None = None
    result: AgentExecutionResult | None = None


async def run_cashflow_workflow(
    *,
    request: AgentExecutionRequest,
    blackboard: SharedCaseBlackboard,
    context: dict[str, Any],
    agent: CashFlowAnalysisAgent,
    settings: PlatformSettings | None = None,
    ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD,
    enable_llm: bool | None = None,
) -> AgentExecutionResult:
    """Execute Cash-Flow Analysis as a native Agno Workflow (mirrors `doc_verify`)."""
    cfg = resolve_platform_settings(settings)
    llm_enabled = cfg.enable_llm_reasoning if enable_llm is None else enable_llm
    started_at = datetime.now(UTC)
    t0 = time.perf_counter()
    st = _CashFlowWorkflowState()

    def scan_security(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        for idx, doc in enumerate(context.get("documents") or []):
            if isinstance(doc, dict):
                flags, _ = scan_document_fields(
                    doc.get("raw_text_preview") or "",
                    field_prefix=f"doc[{idx}].raw_text",
                )
                st.prompt_injection_flags.extend(flags)
        for idx, txn in enumerate((context.get("transactions") or [])[:200]):
            if isinstance(txn, dict):
                flags, _ = scan_document_fields(
                    txn.get("narration") or "",
                    field_prefix=f"txn[{idx}].narration",
                )
                st.prompt_injection_flags.extend(flags)
        logger.info(
            "[cashflow_agent] step=security_scan case_id=%s flags=%d duration_ms=%d",
            request.case_id,
            len(st.prompt_injection_flags),
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"flags": len(st.prompt_injection_flags)})

    def run_deterministic(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        verified = compute_verified_case_financials(
            context,
            case_id=request.case_id,
            borrower_id=request.borrower_id,
            blackboard=blackboard,
            ocr_confidence_threshold=ocr_confidence_threshold,
            request=request,
        )
        st.verified = verified
        metrics = verified["metrics"]
        spec_outputs = verified["spec_outputs"]
        doc_quality = verified["doc_quality"]
        blackboard.financial_metrics = metrics
        st.metrics_hash = compute_snapshot_hash(metrics)
        st.det_summary = (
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
        logger.info(
            "[cashflow_agent] step=deterministic_cashflow case_id=%s data_quality=%s dscr_existing=%s dscr_after=%s flags=%d findings=%d upstream_doc_verify=%s duration_ms=%d",
            request.case_id,
            spec_outputs["data_quality"],
            spec_outputs["dscr_existing_only"],
            spec_outputs["dscr_after_proposed_loan"],
            len(spec_outputs["flags"]),
            len(verified["all_findings"]),
            doc_quality.agent1_status,
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"data_quality": spec_outputs["data_quality"]})

    async def run_llm(_: StepInput) -> StepOutput:
        assert st.verified is not None
        step_t0 = time.perf_counter()
        st.reasoning = await _run_cashflow_reasoning_agent(
            settings=cfg,
            application_id=st.verified["spec_outputs"]["application_id"],
            det_summary=st.det_summary,
            metrics=st.verified["metrics"],
            flags=list(st.verified["spec_outputs"]["flags"]),
        )
        logger.info(
            "[cashflow_agent] step=agno_reasoning_agent case_id=%s provider=%s model=%s fallback=%s duration_ms=%d",
            request.case_id,
            st.reasoning.provider,
            st.reasoning.model,
            st.reasoning.fallback_used,
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(
            content={"provider": st.reasoning.provider, "fallback": st.reasoning.fallback_used}
        )

    def enforce_and_finalize(_: StepInput) -> StepOutput:
        assert st.verified is not None
        step_t0 = time.perf_counter()
        merged_inputs = st.verified["merged_inputs"]
        tx_analysis = st.verified["tx_analysis"]
        cat_summary = st.verified["cat_summary"]
        metrics = st.verified["metrics"]
        doc_quality = st.verified["doc_quality"]
        ocr_reconciliation = st.verified["ocr_reconciliation"]
        spec_outputs = st.verified["spec_outputs"]
        all_findings = st.verified["all_findings"]

        verify_source_immutability(st.metrics_hash, metrics)

        reasoning = st.reasoning
        if reasoning is None:
            reason = "configured_deterministic_only" if not llm_enabled else "reasoning_skipped"
            reasoning = _CashFlowReasoningOutput(
                report=_build_cashflow_fallback_report(
                    st.det_summary,
                    list(spec_outputs["flags"]),
                    reason=reason,
                ),
                narrative=st.det_summary,
                provider="deterministic_only",
                model=DeterministicFallbackModel().id,
                fallback_used=False,
                fallback_reason=reason,
                tokens_in=max(1, len(st.det_summary.split())),
                tokens_out=max(1, len(st.det_summary.split())),
            )

        mismatch = metrics.get("gst_vs_bank_mismatch_pct")
        agent.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="orchestrator",
            message_type=(
                "EVIDENCE_GAP" if mismatch is not None and mismatch > 0.25 else "FINDING_REPORT"
            ),
            payload={
                "application_id": spec_outputs["application_id"],
                "cash_available_for_debt_service": spec_outputs["cash_available_for_debt_service"],
                "existing_monthly_debt_service": spec_outputs["existing_monthly_debt_service"],
                "bank_observed_monthly_emi": spec_outputs["bank_observed_monthly_emi"],
                "declared_monthly_repayments": spec_outputs["declared_monthly_repayments"],
                "effective_monthly_debt_service": spec_outputs["effective_monthly_debt_service"],
                "debt_service_basis": spec_outputs["debt_service_basis"],
                "audited_ebitda_inr": spec_outputs["audited_ebitda_inr"],
                "proposed_emi": spec_outputs["proposed_emi"],
                "dscr_existing_only": spec_outputs["dscr_existing_only"],
                "dscr_after_proposed_loan": spec_outputs["dscr_after_proposed_loan"],
                "dscr_bank_verified": metrics.get("dscr_bank_verified"),
                "foir": metrics.get("foir"),
                "gst_vs_bank_mismatch_pct": mismatch,
                "nayak_mpbf_limit_inr": metrics.get("nayak_mpbf_limit_inr"),
                "data_quality": spec_outputs["data_quality"],
                "flags": spec_outputs["flags"],
                "is_financial_evidence_complete": doc_quality.is_financial_evidence_complete,
                "missing_financial_docs": doc_quality.missing_financial_docs,
                "insufficient_financial_records": doc_quality.insufficient_financial_records,
                "ocr_discrepancies_count": len(ocr_reconciliation.discrepancies),
                "supplemented_domains": merged_inputs["supplemented_domains"],
                "business_sales_inr": cat_summary.business_sales_inr,
                "operating_expenses_inr": cat_summary.operating_expenses_inr,
                "operating_expense_evidence_sufficient": (
                    cat_summary.operating_expense_evidence_sufficient
                ),
                "unverified_recurring_obligations_count": len(
                    tx_analysis["unverified_recurring_obligations"]
                ),
            },
        )

        out = CashFlowAnalysisOutput(
            application_id=spec_outputs["application_id"],
            cash_available_for_debt_service=spec_outputs["cash_available_for_debt_service"],
            existing_monthly_debt_service=spec_outputs["existing_monthly_debt_service"],
            bank_observed_monthly_emi=spec_outputs["bank_observed_monthly_emi"],
            declared_monthly_repayments=spec_outputs["declared_monthly_repayments"],
            effective_monthly_debt_service=spec_outputs["effective_monthly_debt_service"],
            debt_service_basis=spec_outputs["debt_service_basis"],
            audited_ebitda_inr=spec_outputs["audited_ebitda_inr"],
            proposed_emi=spec_outputs["proposed_emi"],
            dscr_existing_only=spec_outputs["dscr_existing_only"],
            dscr_after_proposed_loan=spec_outputs["dscr_after_proposed_loan"],
            data_quality=spec_outputs["data_quality"],
            flags=spec_outputs["flags"],
            evidence_refs=spec_outputs["evidence_refs"],
            transaction_categorization=cat_summary,
            monthly_cashflow=tx_analysis["monthly_cashflow"],
            recurring_operating_expenses=tx_analysis["recurring_operating_expenses"],
            recurring_debt_obligations=tx_analysis["recurring_debt_obligations"],
            unverified_recurring_obligations=tx_analysis["unverified_recurring_obligations"],
            average_monthly_business_inflow_inr=tx_analysis["average_monthly_business_inflow_inr"],
            average_monthly_operating_expense_inr=(
                tx_analysis["average_monthly_operating_expense_inr"]
            ),
            average_monthly_debt_repayment_inr=tx_analysis["average_monthly_debt_repayment_inr"],
            average_monthly_net_cash_flow_inr=tx_analysis["average_monthly_net_cash_flow_inr"],
            average_monthly_balance_inr=tx_analysis["average_monthly_balance_inr"],
            categorized_transactions_lineage=tx_analysis["categorized_transactions_lineage"],
            metrics=metrics,
            narrative=reasoning.narrative,
            document_quality=doc_quality,
            ocr_reconciliation=ocr_reconciliation,
            data_sources_used=merged_inputs["data_sources_used"],
            evidence_lineage=merged_inputs["evidence_lineage"],
            llm_reasoning=reasoning.report,
            prompt_injection_flags=sorted(set(st.prompt_injection_flags)),
            deterministic_lock_verified=True,
        ).model_dump()

        ended_at = datetime.now(UTC)
        st.result = AgentExecutionResult(
            agent_id=agent.agent_id,
            agent_name=agent.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=(
                AgentExecutionStatus.COMPLETED
                if not reasoning.fallback_used
                else AgentExecutionStatus.FALLBACK_APPLIED
            ),
            confidence=0.92,
            findings=all_findings,
            evidence_references=spec_outputs["evidence_refs"],
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=reasoning.provider,
            model_name=reasoning.model,
            fallback_level="explicit_fallback" if reasoning.fallback_used else "primary",
            tokens_in=reasoning.tokens_in,
            tokens_out=reasoning.tokens_out,
            input_hash=hash_payload(request.input_payload),
            output_hash=hash_payload(metrics),
        )
        logger.info(
            "[cashflow_agent] step=enforce_and_finalize case_id=%s status=%s a2a_type=%s data_quality=%s llm_ran=%s duration_ms=%d total_ms=%d",
            request.case_id,
            st.result.status.value,
            "EVIDENCE_GAP" if mismatch is not None and mismatch > 0.25 else "FINDING_REPORT",
            spec_outputs["data_quality"],
            st.reasoning is not None,
            int((time.perf_counter() - step_t0) * 1000),
            st.result.duration_ms,
        )
        return StepOutput(content={"status": st.result.status.value})

    workflow = Workflow(
        name="MSMECashFlowAnalysisWorkflow",
        description="Hybrid deterministic + conditional native Agno cash-flow analysis workflow.",
        telemetry=False,
        steps=[
            Step(name="security_scan", executor=scan_security),
            Step(name="deterministic_cashflow", executor=run_deterministic),
            Condition(
                name="conditional_llm_reasoning",
                evaluator=lambda _: bool(llm_enabled),
                steps=[Step(name="agno_reasoning_agent", executor=run_llm)],
            ),
            Step(name="enforce_and_finalize", executor=enforce_and_finalize),
        ],
    )
    await workflow.arun(input={"case_id": request.case_id})
    if st.result is None:
        raise RuntimeError("CashFlow workflow completed without producing a result.")
    return st.result


class CashFlowAnalysisAgent(BaseUnderwritingAgent):
    agent_id = "AGT_CASH_02"
    agent_name = "cashflow_agent"
    feature_name = "cashflow_analysis"

    def __init__(
        self,
        *args: Any,
        ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD,
        settings: PlatformSettings | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.ocr_confidence_threshold = float(ocr_confidence_threshold)
        self.settings = settings
        self.toolkit = CashFlowToolkit()
        self.agno_agent = build_cashflow_agent(self.settings)

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        return await run_cashflow_workflow(
            request=request,
            blackboard=blackboard,
            context=context,
            agent=self,
            settings=self.settings,
            ocr_confidence_threshold=self.ocr_confidence_threshold,
        )
