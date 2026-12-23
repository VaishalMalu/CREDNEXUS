"""Financial document availability and quality assessment consuming Agent 1 output."""

from __future__ import annotations

import uuid
from typing import Any

from agents.cashflow_analysis.rules import (
    DEFAULT_OCR_CONFIDENCE_THRESHOLD,
    get_default_rules,
)
from agents.cashflow_analysis.schemas import DocumentQualitySummary
from orchestration.contract import AgentExecutionStatus, AgentFindingDTO, FindingSeverity

_RULES = get_default_rules()
_FINANCIAL_CHECKLIST_CODES = _RULES.financial_checklist_codes
_FINANCIAL_DOC_KEYWORDS = _RULES.financial_doc_keywords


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
