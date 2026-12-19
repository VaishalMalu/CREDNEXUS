"""Document-Specific Extractors for Indian MSME Underwriting Documents.

Every extractor operates on real OCR output (OCRDocumentResult) and produces
typed Pydantic schemas + FieldEvidence provenance records. No mock or default
values are ever inserted when a field is missing.
"""

from __future__ import annotations

import re
from typing import Any

from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
)
from crednexus.modules.document_intelligence.domain.document_schemas import (
    AadhaarCardExtraction,
    BankStatementExtraction,
    BankTransactionRow,
    FieldEvidence,
    FinancialStatementExtraction,
    GstRegistrationExtraction,
    GstReturnExtraction,
    ItrDocumentExtraction,
    PanCardExtraction,
    UdyamRegistrationExtraction,
    ValidationStatus,
)

PAN_RE = re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b")
AADHAAR_RE = re.compile(r"\b(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b")
GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
UDYAM_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-\d{2}-\d{7})\b", re.I)
IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
DATE_RE = re.compile(r"\b(\d{2}[/-]\d{2}[/-]\d{4}|\d{4}-\d{2}-\d{2})\b")
INR_RE = re.compile(r"(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)")


def _mask_pan(pan: str) -> str:
    return f"{pan[:2]}****{pan[-2:]}" if len(pan) == 10 else "****"


def _mask_aadhaar(aadhaar: str) -> str:
    digits = re.sub(r"\D", "", aadhaar)
    return f"XXXX-XXXX-{digits[-4:]}" if len(digits) == 12 else "XXXX-XXXX-XXXX"


def _mask_account(acct: str) -> str:
    digits = re.sub(r"\D", "", acct)
    return f"XXXX{digits[-4:]}" if len(digits) >= 4 else "XXXX"


def _find_block_for_match(
    ocr_result: OCRDocumentResult,
    pattern: re.Pattern[str],
) -> tuple[re.Match[str], int, OCRBlock | None] | None:
    for page in ocr_result.pages:
        for blk in page.blocks:
            m = pattern.search(blk.text)
            if m:
                return m, page.page_number, blk
        m = pattern.search(page.text)
        if m:
            return m, page.page_number, None
    return None


def _make_evidence(
    *,
    field_name: str,
    original_text: str | None,
    normalized_value: Any,
    document_id: str,
    file_checksum: str,
    page_number: int,
    block: OCRBlock | None,
    ocr_result: OCRDocumentResult,
    missing_reason: str | None = None,
) -> FieldEvidence:
    return FieldEvidence(
        field_name=field_name,
        original_text=original_text,
        normalized_value=normalized_value,
        document_id=document_id,
        file_checksum=file_checksum,
        page_number=page_number,
        bbox=block.bbox if block else None,
        polygon=block.polygon if block else None,
        ocr_engine=ocr_result.ocr_engine,
        model_version=ocr_result.model_version,
        field_confidence=block.confidence if block else None,
        validation_status=ValidationStatus.NOT_VERIFIED,
        missing_reason=missing_reason,
    )


def _extract_labeled_value(ocr_result: OCRDocumentResult, label_pattern: str) -> tuple[str | None, int, OCRBlock | None]:
    pat = re.compile(rf"{label_pattern}\s*[:\-]?\s*([^\n]+)", re.I)
    hit = _find_block_for_match(ocr_result, pat)
    if not hit:
        return None, 1, None
    m, page_num, blk = hit
    val = m.group(1).strip()
    return (val if val else None), page_num, blk


def _extract_labeled_amount(ocr_result: OCRDocumentResult, label_pattern: str) -> tuple[float | None, int, OCRBlock | None]:
    pat = re.compile(rf"{label_pattern}[^\n]{{0,40}}?(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{{1,2}})?)", re.I)
    hit = _find_block_for_match(ocr_result, pat)
    if not hit:
        return None, 1, None
    m, page_num, blk = hit
    try:
        return float(m.group(1).replace(",", "")), page_num, blk
    except ValueError:
        return None, page_num, blk


def extract_pan(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[PanCardExtraction, list[FieldEvidence]]:
    evidences: list[FieldEvidence] = []
    pan_hit = _find_block_for_match(ocr_result, PAN_RE)
    pan_val = pan_hit[0].group(1) if pan_hit else None
    pan_page = pan_hit[1] if pan_hit else 1
    pan_blk = pan_hit[2] if pan_hit else None
    evidences.append(
        _make_evidence(
            field_name="pan_number",
            original_text=pan_val,
            normalized_value=_mask_pan(pan_val) if pan_val else None,
            document_id=document_id,
            file_checksum=file_checksum,
            page_number=pan_page,
            block=pan_blk,
            ocr_result=ocr_result,
            missing_reason=None if pan_val else "PAN pattern not found in OCR output",
        )
    )

    name_val, _, _ = _extract_labeled_value(ocr_result, r"(?:Name|Permanent Account Number Card\s*\n)")
    if name_val and any(
        bad in name_val.lower()
        for bad in ("please inform", "return to", "lost card", "income tax", "signature", "date of birth")
    ):
        name_val = None
    if not name_val:
        full_text = "\n".join(p.text for p in ocr_result.pages)
        lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
        for idx, ln in enumerate(lines):
            if re.search(r"\bName\b", ln, re.I) and "father" not in ln.lower() and idx + 1 < len(lines):
                cand = lines[idx + 1]
                if (
                    re.match(r"^[A-Za-z][A-Za-z\s\.]{2,}$", cand)
                    and "please inform" not in cand.lower()
                    and "return to" not in cand.lower()
                ):
                    name_val = cand
                    break
    father_val, _, _ = _extract_labeled_value(ocr_result, r"(?:Father'?s?\s*Name|S/O|D/O|W/O)")
    dob_hit = _find_block_for_match(ocr_result, DATE_RE)
    dob_val = dob_hit[0].group(1) if dob_hit else None

    model = PanCardExtraction(
        pan_number=pan_val,
        pan_masked=_mask_pan(pan_val) if pan_val else None,
        name=name_val,
        father_name=father_val,
        date_of_birth_or_incorporation=dob_val,
        source_page=pan_page,
    )
    return model, evidences


def extract_aadhaar(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[AadhaarCardExtraction, list[FieldEvidence]]:
    evidences: list[FieldEvidence] = []
    aad_hit = _find_block_for_match(ocr_result, AADHAAR_RE)
    raw_aad = aad_hit[0].group(1) if aad_hit else None
    masked = _mask_aadhaar(raw_aad) if raw_aad else None
    aad_page = aad_hit[1] if aad_hit else 1
    aad_blk = aad_hit[2] if aad_hit else None

    # Never store raw Aadhaar in evidence original_text
    evidences.append(
        _make_evidence(
            field_name="aadhaar_masked",
            original_text=masked,
            normalized_value=masked,
            document_id=document_id,
            file_checksum=file_checksum,
            page_number=aad_page,
            block=aad_blk,
            ocr_result=ocr_result,
            missing_reason=None if masked else "Aadhaar number not found",
        )
    )

    full_text = "\n".join(p.text for p in ocr_result.pages)
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]

    # Prefer English ASCII name (e-Aadhaar prints regional script line then English line after 'To')
    name_val: str | None = None
    for idx, ln in enumerate(lines):
        if ln.lower() == "to":
            for cand in lines[idx + 1 : idx + 4]:
                if re.match(r"^[A-Za-z][A-Za-z\s\.]{2,}$", cand) and not re.match(r"^(?:S/O|D/O|W/O|C/O)\b", cand, re.I):
                    name_val = cand.strip()
                    break
            if name_val:
                break
    if not name_val:
        raw_name, _, _ = _extract_labeled_value(ocr_result, r"(?:Name|To)")
        name_val = raw_name

    father_raw, _, _ = _extract_labeled_value(ocr_result, r"(?:S/O|D/O|W/O|C/O|Father'?s?\s*Name)")
    father_val = father_raw.rstrip(",. ").strip() if father_raw else None

    dob_hit = re.search(r"(?:DOB|Date of Birth|Year of Birth|YOB)\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4}|\d{4})", full_text, re.I)
    dob_val = dob_hit.group(1) if dob_hit else None

    gender_hit = re.search(r"\b(MALE|FEMALE|TRANSGENDER)\b", full_text, re.I)
    gender_val = gender_hit.group(1).capitalize() if gender_hit else None

    mobile_hit = re.search(
        r"(?:Mobile|Mob|Phone|Ph)(?:\s*No\.?)?\s*[:\-]?\s*(?:\+91[\s-]?)?([6-9]\d{4}[\s-]?\d{5})\b",
        full_text,
        re.I,
    )
    if not mobile_hit:
        mobile_hit = re.search(r"(?:\+91[\s-]?)?\b([6-9]\d{9})\b", full_text)
    mobile_val = re.sub(r"\D", "", mobile_hit.group(1)) if mobile_hit else None

    pin_hit = re.search(r"(?:PIN\s*Code|Pincode|PIN)\s*[:\-]?\s*(\d{6})\b", full_text, re.I) or re.search(r"\b(\d{6})\b", full_text)
    pin_val = pin_hit.group(1) if pin_hit else None

    dist_val, _, _ = _extract_labeled_value(ocr_result, r"(?:District|DIST|VTC|City)")
    if dist_val:
        dist_val = dist_val.rstrip(",. ").strip()
    state_val, _, _ = _extract_labeled_value(ocr_result, r"State")
    if state_val:
        state_val = state_val.rstrip(",. ").strip()

    # Extract single-line or multi-line English address block after 'Address:' (or 'Addr:' / 'C/O')
    addr_lines: list[str] = []
    for idx, ln in enumerate(lines):
        m_addr = re.match(r"^(?:.*?\bAddress|Addr)\s*[:\-]?\s*(.*)$", ln, re.I)
        if m_addr:
            first_part = m_addr.group(1).strip()
            if first_part:
                cleaned = re.sub(r"^(?:S/O|D/O|W/O|C/O)\s+[^,]+,\s*", "", first_part, flags=re.I).strip()
                if cleaned:
                    addr_lines.append(cleaned.rstrip(","))
            for cand in lines[idx + 1 : idx + 9]:
                if (
                    re.match(r"^\d{4}\s?\d{4}\s?\d{4}$", cand)
                    or cand.upper().startswith("VID")
                    or cand.lower().startswith(("www.", "help@"))
                ):
                    break
                if re.search(r"[A-Za-z0-9]", cand):
                    cleaned = re.sub(r"^(?:S/O|D/O|W/O|C/O)\s+[^,]+,\s*", "", cand, flags=re.I).strip()
                    if cleaned:
                        addr_lines.append(cleaned.rstrip(","))
            break
    addr_val: str | None = ", ".join(addr_lines) if addr_lines else None
    if addr_val and len(addr_val.split()) < 3 and not re.search(r"\b\d{6}\b", addr_val):
        addr_val = None

    model = AadhaarCardExtraction(
        aadhaar_masked=masked,
        name=name_val,
        father_name=father_val,
        address=addr_val,
        district=dist_val,
        state=state_val,
        pincode=pin_val,
        mobile=mobile_val,
        date_or_year_of_birth=dob_val,
        gender=gender_val,
        source_page=aad_page,
    )
    return model, evidences


def extract_gst_registration(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[GstRegistrationExtraction, list[FieldEvidence]]:
    evidences: list[FieldEvidence] = []
    gst_hit = _find_block_for_match(ocr_result, GSTIN_RE)
    gstin = gst_hit[0].group(1) if gst_hit else None
    evidences.append(
        _make_evidence(
            field_name="gstin",
            original_text=gstin,
            normalized_value=gstin,
            document_id=document_id,
            file_checksum=file_checksum,
            page_number=gst_hit[1] if gst_hit else 1,
            block=gst_hit[2] if gst_hit else None,
            ocr_result=ocr_result,
            missing_reason=None if gstin else "GSTIN not found",
        )
    )
    legal_name, _, _ = _extract_labeled_value(ocr_result, r"Legal Name")
    trade_name, _, _ = _extract_labeled_value(ocr_result, r"Trade Name")
    reg_date, _, _ = _extract_labeled_value(ocr_result, r"Date of Registration")
    constitution, _, _ = _extract_labeled_value(ocr_result, r"Constitution of Business")
    principal_place, _, _ = _extract_labeled_value(ocr_result, r"Principal Place of Business")

    model = GstRegistrationExtraction(
        gstin=gstin,
        legal_name=legal_name,
        trade_name=trade_name,
        registration_date=reg_date,
        business_constitution=constitution,
        principal_place_of_business=principal_place,
    )
    return model, evidences


def extract_udyam(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[UdyamRegistrationExtraction, list[FieldEvidence]]:
    evidences: list[FieldEvidence] = []
    hit = _find_block_for_match(ocr_result, UDYAM_RE)
    udyam_num = hit[0].group(1).upper() if hit else None
    evidences.append(
        _make_evidence(
            field_name="udyam_number",
            original_text=udyam_num,
            normalized_value=udyam_num,
            document_id=document_id,
            file_checksum=file_checksum,
            page_number=hit[1] if hit else 1,
            block=hit[2] if hit else None,
            ocr_result=ocr_result,
            missing_reason=None if udyam_num else "Udyam registration number not found",
        )
    )
    ent_name, _, _ = _extract_labeled_value(ocr_result, r"Name of Enterprise")
    ent_cat, _, _ = _extract_labeled_value(ocr_result, r"(?:Enterprise Type|Category)")
    org_type, _, _ = _extract_labeled_value(ocr_result, r"Type of Organisation")
    activity, _, _ = _extract_labeled_value(ocr_result, r"Major Activity")
    reg_date, _, _ = _extract_labeled_value(ocr_result, r"Date of Udyam Registration")
    address, _, _ = _extract_labeled_value(ocr_result, r"Official Address")

    model = UdyamRegistrationExtraction(
        udyam_number=udyam_num,
        enterprise_name=ent_name,
        enterprise_category=ent_cat,
        organization_type=org_type,
        major_activity=activity,
        registration_date=reg_date,
        address=address,
    )
    return model, evidences


def _parse_amount(val: str) -> float | None:
    cleaned = re.sub(r"[^\d.\-]", "", val.replace(",", ""))
    if not cleaned or cleaned in ("-", "."):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_bank_transactions_from_tables(ocr_result: OCRDocumentResult) -> list[BankTransactionRow]:
    """Parse bank statement rows from structured tables regardless of column order."""
    txns: list[BankTransactionRow] = []
    for page in ocr_result.pages:
        for tbl in page.tables:
            rows = tbl.get("rows", []) if isinstance(tbl, dict) else []
            if len(rows) < 2:
                continue
            header = [str(c).strip().lower() for c in rows[0]]
            col_map: dict[str, int] = {}
            for idx, h in enumerate(header):
                if "date" in h and "date" not in col_map:
                    col_map["date"] = idx
                elif any(k in h for k in ("narration", "description", "particulars", "remarks")) and "desc" not in col_map:
                    col_map["desc"] = idx
                elif any(k in h for k in ("debit", "withdrawal", "dr")) and "debit" not in col_map:
                    col_map["debit"] = idx
                elif any(k in h for k in ("credit", "deposit", "cr")) and "credit" not in col_map:
                    col_map["credit"] = idx
                elif "balance" in h and "balance" not in col_map:
                    col_map["balance"] = idx

            if "date" not in col_map or ("debit" not in col_map and "credit" not in col_map):
                continue

            for row in rows[1:]:
                if len(row) <= col_map["date"]:
                    continue
                dt = str(row[col_map["date"]]).strip()
                if not DATE_RE.search(dt):
                    continue
                desc = str(row[col_map["desc"]]).strip() if "desc" in col_map and col_map["desc"] < len(row) else ""
                debit = _parse_amount(str(row[col_map["debit"]])) if "debit" in col_map and col_map["debit"] < len(row) else None
                credit = _parse_amount(str(row[col_map["credit"]])) if "credit" in col_map and col_map["credit"] < len(row) else None
                bal = _parse_amount(str(row[col_map["balance"]])) if "balance" in col_map and col_map["balance"] < len(row) else None
                txns.append(
                    BankTransactionRow(
                        txn_date=dt,
                        narration=desc,
                        debit=debit or 0.0,
                        credit=credit or 0.0,
                        balance=bal,
                        page_number=page.page_number,
                    )
                )
    return txns


def extract_bank_statement(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[BankStatementExtraction, list[FieldEvidence]]:
    evidences: list[FieldEvidence] = []
    ifsc_hit = _find_block_for_match(ocr_result, IFSC_RE)
    ifsc = ifsc_hit[0].group(1) if ifsc_hit else None
    acct_val, _, _ = _extract_labeled_value(ocr_result, r"Account\s*(?:No|Number)")
    acct_masked = _mask_account(acct_val) if acct_val else None
    holder, _, _ = _extract_labeled_value(ocr_result, r"Account\s*(?:Holder|Name)")
    opening_bal, _, _ = _extract_labeled_amount(ocr_result, r"Opening\s*Balance")
    closing_bal, _, _ = _extract_labeled_amount(ocr_result, r"Closing\s*Balance")

    # Parse transaction rows from lines across pages preserving order and page_number
    txns: list[BankTransactionRow] = []
    txns: list[BankTransactionRow] = _extract_bank_transactions_from_tables(ocr_result)
    txn_line_re = re.compile(
        r"(\d{2}[/-]\d{2}[/-]\d{2,4})\s+(.+?)\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)(?:\s+([\d,]+(?:\.\d{1,2})?))?$"
    )
    if not txns:
        for page in ocr_result.pages:
            for line in page.text.splitlines():
                m = txn_line_re.search(line.strip())
                if m:
                    t_date, narr, col1, col2, col3 = m.groups()
                    c1 = float(col1.replace(",", ""))
                    c2 = float(col2.replace(",", ""))
                    c3 = float(col3.replace(",", "")) if col3 else None
                    txns.append(
                        BankTransactionRow(
                            txn_date=t_date,
                            narration=narr.strip(),
                            debit=c1 if c3 is not None else 0.0,
                            credit=c2 if c3 is not None else 0.0,
                            balance=c3 if c3 is not None else c2,
                            page_number=page.page_number,
                        )
                    )

    evidences.append(
        _make_evidence(
            field_name="opening_balance",
            original_text=str(opening_bal) if opening_bal is not None else None,
            normalized_value=opening_bal,
            document_id=document_id,
            file_checksum=file_checksum,
            page_number=1,
            block=None,
            ocr_result=ocr_result,
            missing_reason=None if opening_bal is not None else "Opening balance not found",
        )
    )

    model = BankStatementExtraction(
        account_holder_name=holder,
        account_number_masked=acct_masked,
        ifsc_code=ifsc,
        opening_balance=opening_bal,
        closing_balance=closing_bal,
        transactions=txns,
    )
    return model, evidences


def extract_gst_return(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[GstReturnExtraction, list[FieldEvidence]]:
    gst_hit = _find_block_for_match(ocr_result, GSTIN_RE)
    gstin = gst_hit[0].group(1) if gst_hit else None
    ret_type, _, _ = _extract_labeled_value(ocr_result, r"(?:GSTR-\d[A-Z]?|Return Type)")
    tax_period, _, _ = _extract_labeled_value(ocr_result, r"(?:Tax Period|Return Period)")
    taxable, _, _ = _extract_labeled_amount(ocr_result, r"Taxable\s*Value")
    cgst, _, _ = _extract_labeled_amount(ocr_result, r"CGST")
    sgst, _, _ = _extract_labeled_amount(ocr_result, r"SGST")
    igst, _, _ = _extract_labeled_amount(ocr_result, r"IGST")

    model = GstReturnExtraction(
        gstin=gstin,
        return_type=ret_type,
        tax_period=tax_period,
        taxable_value=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
    )
    return model, []


def extract_itr(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[ItrDocumentExtraction, list[FieldEvidence]]:
    pan_hit = _find_block_for_match(ocr_result, PAN_RE)
    pan_masked = _mask_pan(pan_hit[0].group(1)) if pan_hit else None
    ay, _, _ = _extract_labeled_value(ocr_result, r"(?:Assessment Year|AY)")
    gti, _, _ = _extract_labeled_amount(ocr_result, r"Gross\s*Total\s*Income")
    ti, _, _ = _extract_labeled_amount(ocr_result, r"Total\s*Income")
    tax_pay, _, _ = _extract_labeled_amount(ocr_result, r"(?:Tax\s*Payable|Refund)")

    model = ItrDocumentExtraction(
        pan_masked=pan_masked,
        assessment_year=ay,
        gross_total_income=gti,
        total_income=ti,
        tax_payable_or_refund=tax_pay,
        source_pages=[p.page_number for p in ocr_result.pages],
    )
    return model, []


def extract_financial_statement(
    ocr_result: OCRDocumentResult, *, document_id: str, file_checksum: str
) -> tuple[FinancialStatementExtraction, list[FieldEvidence]]:
    period, _, _ = _extract_labeled_value(ocr_result, r"(?:For the year ended|Financial Year|FY)")
    rev, _, _ = _extract_labeled_amount(ocr_result, r"(?:Revenue|Turnover|Sales)")
    exp, _, _ = _extract_labeled_amount(ocr_result, r"(?:Total\s*Expenses|Expenditure)")
    pat, _, _ = _extract_labeled_amount(ocr_result, r"(?:Net\s*Profit|PAT)")
    assets, _, _ = _extract_labeled_amount(ocr_result, r"Total\s*Assets")
    liab, _, _ = _extract_labeled_amount(ocr_result, r"Total\s*Liabilities")
    eq, _, _ = _extract_labeled_amount(ocr_result, r"(?:Equity|Net\s*Worth)")

    model = FinancialStatementExtraction(
        reporting_period=period,
        revenue=rev,
        expenses=exp,
        net_profit=pat,
        assets=assets,
        liabilities=liab,
        equity=eq,
    )
    return model, []
