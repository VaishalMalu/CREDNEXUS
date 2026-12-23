"""OCR/PDF extraction, reliability gating, source merging, and OCR-vs-DB reconciliation."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

from agents.cashflow_analysis.rules import get_default_rules
from agents.cashflow_analysis.schemas import (
    OcrDiscrepancyItem,
    OcrReconciliationSummary,
)
from agents.cashflow_analysis.steps.input_adapter import (
    _canonical_financial_doc_type,
    _normalize_period_key,
    _safe_float,
)
from modules.document_intelligence.application.services.pdf_extractor import (
    extract_document_content,
)
from modules.document_intelligence.domain.schemas import ExtractedCaseDocumentPackage
from orchestration.contract import AgentFindingDTO, FindingSeverity, SharedCaseBlackboard

logger = logging.getLogger(__name__)

_RULES = get_default_rules()
DEFAULT_OCR_CONFIDENCE_THRESHOLD = _RULES.ocr_confidence_threshold
_OCR_RECONCILIATION_TOLERANCE_PCT = _RULES.ocr_reconciliation_tolerance_pct
_FINANCIAL_DOC_TYPES = set(_RULES.financial_doc_types)
_OUTSIDE_LIABILITY_FIELDS = _RULES.outside_liability_fields
_CURRENT_RATIO_ASSET_FIELDS = _RULES.current_ratio_asset_fields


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
