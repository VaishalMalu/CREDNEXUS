"""Cross-document identifier & financial reconciliation with ambiguity detection."""

from __future__ import annotations

import uuid

from agents.doc_verify.schemas.input import ApplicationContext
from agents.doc_verify.schemas.output import (
    AmbiguousDiscrepancy,
    CheckStatus,
    CrossDocumentCheck,
    HumanReviewItem,
    VerificationIssue,
)
from agents.doc_verify.schemas.rules import IssueSeverity, ValidationRuleSet
from agents.doc_verify.validators.format_validators import PAN_RE, parse_amount
from agents.doc_verify.validators.fuzzy_matcher import match_addresses, match_names
from agents.doc_verify.validators.quality_validators import canonical_doc_type
from shared.security.pii_masker import mask_gstin, mask_pan


def _pct_variance(a: float, b: float) -> float:
    denom = max(abs(a), abs(b), 1.0)
    return round((abs(a - b) / denom) * 100.0, 2)


def _make_issue(
    counter: list[int],
    *,
    rule_id: str,
    category: str,
    severity: IssueSeverity,
    message: str,
    related_document_ids: list[str] | None = None,
    field_name: str | None = None,
    expected_value: str | None = None,
    observed_value: str | None = None,
    requires_human_review: bool = False,
    recommended_action: str = "",
) -> VerificationIssue:
    counter[0] += 1
    return VerificationIssue(
        issue_id=f"ISS_{counter[0]:04d}",
        rule_id=rule_id,
        category=category,
        severity=severity,
        related_document_ids=related_document_ids or [],
        field_name=field_name,
        expected_value=expected_value,
        observed_value=observed_value,
        message=message,
        is_deterministic=True,
        requires_human_review=requires_human_review,
        recommended_action=recommended_action,
    )


def run_cross_document_validation(
    context: ApplicationContext,
    rules: ValidationRuleSet,
    counter: list[int],
) -> tuple[
    list[CrossDocumentCheck],
    list[VerificationIssue],
    list[AmbiguousDiscrepancy],
    list[HumanReviewItem],
]:
    """Compare identifiers and financial totals across borrower profile & all documents."""
    checks: list[CrossDocumentCheck] = []
    issues: list[VerificationIssue] = []
    ambiguous: list[AmbiguousDiscrepancy] = []
    review_items: list[HumanReviewItem] = []

    borrower = context.borrower
    chk_idx = 0

    def next_chk_id() -> str:
        nonlocal chk_idx
        chk_idx += 1
        return f"XCHK_{chk_idx:03d}"

    def add_ambiguity(
        *,
        category: str,
        doc_ids: list[str],
        field_name: str,
        left_val: str,
        right_val: str,
        reason: str,
        similarity: float | None = None,
        variance_pct: float | None = None,
        hint: str = "",
        severity: IssueSeverity = IssueSeverity.MEDIUM,
    ) -> str:
        disc_id = f"AMB_{uuid.uuid4().hex[:8].upper()}"
        ambiguous.append(
            AmbiguousDiscrepancy(
                discrepancy_id=disc_id,
                category=category,
                document_ids=doc_ids,
                field_name=field_name,
                left_value=left_val,
                right_value=right_val,
                similarity_score=similarity,
                variance_pct=variance_pct,
                reason_ambiguous=reason,
                deterministic_hint=hint,
            )
        )
        review_items.append(
            HumanReviewItem(
                review_id=f"REV_{uuid.uuid4().hex[:10].upper()}",
                application_id=context.application_id,
                document_id=doc_ids[0] if doc_ids else None,
                field_name=field_name,
                extracted_value=f"{left_val} vs {right_val}",
                reason=reason,
                severity=severity,
                suggested_action="Review ambiguous cross-document discrepancy before approving.",
            )
        )
        return disc_id

    # Collect structured values across all documents
    pans: dict[str, str] = {}
    gstins: dict[str, str] = {}
    udyams: dict[str, str] = {}
    ifscs: dict[str, str] = {}
    entity_names: dict[str, str] = {}
    owner_names: dict[str, str] = {}
    addresses: dict[str, str] = {}

    bank_credits: list[tuple[str, float]] = []
    gst_turnovers: list[tuple[str, float]] = []
    gstr1_vals: list[tuple[str, float]] = []
    gstr3b_vals: list[tuple[str, float]] = []
    itr_receipts: list[tuple[str, float]] = []
    fs_revenues: list[tuple[str, float]] = []

    if borrower.pan_number and PAN_RE.match(borrower.pan_number.strip().upper()):
        pans["BORROWER_PROFILE"] = borrower.pan_number.strip().upper()
    if borrower.gstin:
        gstins["BORROWER_PROFILE"] = borrower.gstin.strip().upper()
        if len(borrower.gstin.strip()) == 15:
            pans.setdefault("BORROWER_GSTIN_EMBEDDED", borrower.gstin.strip().upper()[2:12])
    if borrower.udyam_number:
        udyams["BORROWER_PROFILE"] = borrower.udyam_number.strip().upper()
    if borrower.ifsc_code:
        ifscs["BORROWER_PROFILE"] = borrower.ifsc_code.strip().upper()
    if borrower.legal_name or borrower.business_name:
        entity_names["BORROWER_PROFILE"] = borrower.legal_name or borrower.business_name
    if borrower.owner_name:
        owner_names["BORROWER_PROFILE"] = borrower.owner_name
    if borrower.registered_address or borrower.business_address:
        addresses["BORROWER_PROFILE"] = borrower.registered_address or borrower.business_address or ""

    for doc in context.documents:
        canon = canonical_doc_type(doc.doc_type)
        fmap = doc.get_field_map()
        label = f"{canon}:{doc.document_id}"

        pan_val = fmap.get("pan_number")
        if pan_val and PAN_RE.match(str(pan_val).strip().upper()):
            pans[label] = str(pan_val).strip().upper()

        gst_val = fmap.get("gstin")
        if gst_val:
            g_clean = str(gst_val).strip().upper()
            gstins[label] = g_clean
            if len(g_clean) == 15 and PAN_RE.match(g_clean[2:12]):
                pans[f"{label}:EMBEDDED"] = g_clean[2:12]

        udyam_val = fmap.get("udyam_number")
        if udyam_val:
            udyams[label] = str(udyam_val).strip().upper()

        ifsc_val = fmap.get("ifsc_code")
        if ifsc_val:
            ifscs[label] = str(ifsc_val).strip().upper()

        for nkey in ("legal_name", "enterprise_name", "trade_name", "account_holder_name", "business_name"):
            if fmap.get(nkey):
                entity_names[label] = str(fmap[nkey]).strip()
                break

        if canon in ("PAN", "AADHAAR") and fmap.get("name"):
            owner_names[label] = str(fmap["name"]).strip()

        for akey in ("principal_place_of_business", "registered_address", "business_address", "address"):
            if fmap.get(akey):
                addresses[label] = str(fmap[akey]).strip()
                break

        # Financial totals
        if canon == "BANK_STATEMENT":
            tot_cr = parse_amount(fmap.get("annualised_credits") or fmap.get("total_credits"))
            if tot_cr is not None and tot_cr > 0:
                bank_credits.append((doc.document_id, tot_cr))
        elif canon == "GST_RETURN":
            ret_type = str(fmap.get("return_type") or "").upper()
            tax_val = parse_amount(fmap.get("taxable_value"))
            if tax_val is not None:
                if "1" in ret_type:
                    gstr1_vals.append((doc.document_id, tax_val))
                elif "3B" in ret_type:
                    gstr3b_vals.append((doc.document_id, tax_val))
                else:
                    gst_turnovers.append((doc.document_id, tax_val))
            g1 = parse_amount(fmap.get("gstr1_outward_taxable_value"))
            g3b = parse_amount(fmap.get("gstr3b_outward_taxable_value"))
            if g1 is not None:
                gstr1_vals.append((doc.document_id, g1))
            if g3b is not None:
                gstr3b_vals.append((doc.document_id, g3b))
            ann = parse_amount(fmap.get("annual_turnover"))
            if ann is not None and ann > 0:
                gst_turnovers.append((doc.document_id, ann))
        elif canon == "ITR":
            gr = parse_amount(fmap.get("gross_receipts") or fmap.get("total_income"))
            if gr is not None and gr > 0:
                itr_receipts.append((doc.document_id, gr))
        elif canon in ("PROFIT_AND_LOSS", "FINANCIAL_STATEMENTS"):
            rev = parse_amount(fmap.get("revenue"))
            if rev is not None and rev > 0:
                fs_revenues.append((doc.document_id, rev))

    # Fold in existing Supabase structured tables (read-only)
    if context.existing_gst_returns:
        s1 = sum(parse_amount(r.get("gstr1_outward_taxable_value")) or 0.0 for r in context.existing_gst_returns)
        s3 = sum(parse_amount(r.get("gstr3b_outward_taxable_value")) or 0.0 for r in context.existing_gst_returns)
        if s1 > 0:
            gstr1_vals.append(("SUPABASE_GST_RETURNS", s1))
        if s3 > 0:
            gstr3b_vals.append(("SUPABASE_GST_RETURNS", s3))
            gst_turnovers.append(("SUPABASE_GST_RETURNS", s3))
    if context.existing_itr_records:
        latest = max(
            context.existing_itr_records,
            key=lambda r: str(r.get("financial_year") or ""),
        )
        gr = parse_amount(latest.get("gross_receipts"))
        if gr and gr > 0:
            itr_receipts.append(("SUPABASE_ITR", gr))
    if context.existing_financial_statements:
        latest = max(
            context.existing_financial_statements,
            key=lambda r: str(r.get("financial_year") or ""),
        )
        rev = parse_amount(latest.get("revenue"))
        if rev and rev > 0:
            fs_revenues.append(("SUPABASE_FS", rev))

    # 1. Exact PAN consistency
    if len(pans) >= 2:
        unique_pans = set(pans.values())
        masked_map = {k: mask_pan(v) or "" for k, v in pans.items()}
        if len(unique_pans) == 1:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="PAN Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.PASS,
                    values_by_document=masked_map,
                    explanation="All PAN references (including PAN embedded in GSTIN) match exactly.",
                )
            )
        else:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="PAN Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.FAIL,
                    severity=IssueSeverity.CRITICAL,
                    values_by_document=masked_map,
                    explanation="Conflicting PAN values detected across application documents.",
                )
            )
            issues.append(
                _make_issue(
                    counter,
                    rule_id="XDOC_PAN_CONFLICT",
                    category="CROSS_DOCUMENT",
                    severity=IssueSeverity.CRITICAL,
                    field_name="pan_number",
                    expected_value="single consistent PAN",
                    observed_value=f"{len(unique_pans)} distinct PANs",
                    message="Conflicting PAN numbers found across borrower profile / documents.",
                    requires_human_review=True,
                    recommended_action="Halt automated approval and verify entity identity documents.",
                )
            )

    # 2. Exact GSTIN consistency
    if len(gstins) >= 2:
        unique_gstins = set(gstins.values())
        masked_map = {k: mask_gstin(v) or "" for k, v in gstins.items()}
        if len(unique_gstins) == 1:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="GSTIN Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.PASS,
                    values_by_document=masked_map,
                    explanation="All GSTIN values match across documents.",
                )
            )
        else:
            # Multi-state GST registrations sharing same PAN can be ambiguous rather than always fraud
            embedded_pans = {g[2:12] for g in unique_gstins if len(g) == 15}
            if len(embedded_pans) == 1:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="GSTIN Consistency",
                        category="IDENTIFIER",
                        status=CheckStatus.AMBIGUOUS,
                        severity=IssueSeverity.MEDIUM,
                        values_by_document=masked_map,
                        explanation="Multiple GSTINs share the same PAN (possible multi-state/branch registrations).",
                        is_ambiguous=True,
                    )
                )
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=list(gstins.keys()),
                    field_name="gstin",
                    left_val=next(iter(masked_map.values())),
                    right_val=list(masked_map.values())[-1],
                    reason="Different GSTINs detected sharing the same embedded PAN (possible branch/state registration).",
                    hint="Confirm whether both branches belong to the borrowing entity.",
                    severity=IssueSeverity.MEDIUM,
                )
            else:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="GSTIN Consistency",
                        category="IDENTIFIER",
                        status=CheckStatus.FAIL,
                        severity=IssueSeverity.CRITICAL,
                        values_by_document=masked_map,
                        explanation="Conflicting GSTINs belong to different PAN entities.",
                    )
                )
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="XDOC_GSTIN_CONFLICT",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.CRITICAL,
                        field_name="gstin",
                        message="Conflicting GSTINs referencing different PANs detected across documents.",
                        requires_human_review=True,
                        recommended_action="Investigate entity ownership discrepancy immediately.",
                    )
                )

    # 3. Udyam consistency
    if len(udyams) >= 2:
        unique_udyams = set(udyams.values())
        checks.append(
            CrossDocumentCheck(
                check_id=next_chk_id(),
                check_name="Udyam Number Consistency",
                category="IDENTIFIER",
                status=CheckStatus.PASS if len(unique_udyams) == 1 else CheckStatus.FAIL,
                severity=None if len(unique_udyams) == 1 else IssueSeverity.HIGH,
                values_by_document=udyams,
                explanation=(
                    "Udyam numbers match consistently."
                    if len(unique_udyams) == 1
                    else "Conflicting Udyam registration numbers detected."
                ),
            )
        )
        if len(unique_udyams) > 1:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="XDOC_UDYAM_CONFLICT",
                    category="CROSS_DOCUMENT",
                    severity=IssueSeverity.HIGH,
                    field_name="udyam_number",
                    observed_value=", ".join(sorted(unique_udyams)),
                    message="Conflicting Udyam numbers found across documents.",
                    requires_human_review=True,
                    recommended_action="Verify active Udyam certificate with borrower.",
                )
            )

    # 4. IFSC consistency
    if len(ifscs) >= 2:
        unique_ifscs = set(ifscs.values())
        if len(unique_ifscs) > 1:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="IFSC Consistency",
                    category="IDENTIFIER",
                    status=CheckStatus.WARNING,
                    severity=IssueSeverity.MEDIUM,
                    values_by_document=ifscs,
                    explanation="Multiple IFSC codes detected (confirm primary disbursement account).",
                    is_ambiguous=True,
                )
            )
            add_ambiguity(
                category="IDENTIFIER",
                doc_ids=list(ifscs.keys()),
                field_name="ifsc_code",
                left_val=sorted(unique_ifscs)[0],
                right_val=sorted(unique_ifscs)[-1],
                reason="Multiple IFSC codes found across documents; may indicate secondary account or merger update.",
                severity=IssueSeverity.MEDIUM,
            )

    # 5. Fuzzy entity name matching
    if len(entity_names) >= 2:
        items = list(entity_names.items())
        anchor_src, anchor_name = items[0]
        fuzzy_cfg = rules.fuzzy_matching
        for other_src, other_name in items[1:]:
            res = match_names(anchor_name, other_name)
            if res.score >= fuzzy_cfg.auto_pass_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Business Name Match",
                        category="IDENTIFIER",
                        status=CheckStatus.PASS,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_name, other_src: other_name},
                        explanation=f"Names match within auto-pass threshold ({res.score:.1f}% via {res.algorithm}).",
                    )
                )
            elif res.score >= fuzzy_cfg.manual_review_low_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Business Name Match",
                        category="IDENTIFIER",
                        status=CheckStatus.AMBIGUOUS,
                        severity=IssueSeverity.MEDIUM,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_name, other_src: other_name},
                        explanation=(
                            f"Ambiguous entity name similarity ({res.score:.1f}%): "
                            f"'{anchor_name}' vs '{other_name}'."
                        ),
                        is_ambiguous=True,
                    )
                )
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="XDOC_NAME_AMBIGUOUS",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.MEDIUM,
                        related_document_ids=[anchor_src, other_src],
                        field_name="legal_name",
                        expected_value=anchor_name,
                        observed_value=other_name,
                        message=f"Business name similarity is in manual-review band ({res.score:.1f}%).",
                        requires_human_review=True,
                        recommended_action="Confirm whether variation is a trade name / abbreviation.",
                    )
                )
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=[anchor_src, other_src],
                    field_name="legal_name",
                    left_val=anchor_name,
                    right_val=other_name,
                    similarity=res.score,
                    reason=f"Fuzzy name match score {res.score:.1f}% falls in ambiguous band "
                    f"[{fuzzy_cfg.manual_review_low_threshold:.0f}, {fuzzy_cfg.auto_pass_threshold:.0f}).",
                    hint=f"Normalized: '{res.normalized_left}' vs '{res.normalized_right}'",
                    severity=IssueSeverity.MEDIUM,
                )
            else:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Business Name Match",
                        category="IDENTIFIER",
                        status=CheckStatus.FAIL,
                        severity=IssueSeverity.HIGH,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_name, other_src: other_name},
                        explanation=(
                            f"Entity name mismatch ({res.score:.1f}%): '{anchor_name}' vs '{other_name}'."
                        ),
                    )
                )
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="XDOC_NAME_MISMATCH",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.HIGH,
                        related_document_ids=[anchor_src, other_src],
                        field_name="legal_name",
                        expected_value=anchor_name,
                        observed_value=other_name,
                        message=f"Business name differs sharply across documents ({res.score:.1f}% similarity).",
                        requires_human_review=True,
                        recommended_action="Verify legal name change certificate or reject mismatched document.",
                    )
                )

    # 6. Fuzzy owner / promoter name matching (e.g. PAN vs Aadhaar vs profile)
    if len(owner_names) >= 2:
        items = list(owner_names.items())
        anchor_src, anchor_name = items[0]
        fuzzy_cfg = rules.fuzzy_matching
        for other_src, other_name in items[1:]:
            res = match_names(anchor_name, other_name)
            if res.score >= fuzzy_cfg.auto_pass_threshold:
                status = CheckStatus.PASS
                sev = None
            elif res.score >= fuzzy_cfg.manual_review_low_threshold:
                status = CheckStatus.AMBIGUOUS
                sev = IssueSeverity.MEDIUM
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=[anchor_src, other_src],
                    field_name="owner_name",
                    left_val=anchor_name,
                    right_val=other_name,
                    similarity=res.score,
                    reason=f"Owner name fuzzy match {res.score:.1f}% is ambiguous (initials/middle name/OCR).",
                    severity=IssueSeverity.MEDIUM,
                )
            else:
                status = CheckStatus.FAIL
                sev = IssueSeverity.HIGH
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="XDOC_OWNER_NAME_MISMATCH",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.HIGH,
                        related_document_ids=[anchor_src, other_src],
                        field_name="owner_name",
                        expected_value=anchor_name,
                        observed_value=other_name,
                        message=f"Owner/promoter name mismatch ({res.score:.1f}% similarity).",
                        requires_human_review=True,
                        recommended_action="Confirm promoter KYC identity documents.",
                    )
                )
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name="Owner/Promoter Name Match",
                    category="IDENTIFIER",
                    status=status,
                    severity=sev,
                    similarity_score=res.score,
                    values_by_document={anchor_src: anchor_name, other_src: other_name},
                    explanation=f"Owner name similarity: {res.score:.1f}%.",
                    is_ambiguous=status == CheckStatus.AMBIGUOUS,
                )
            )

    # 7. Fuzzy address matching
    if len(addresses) >= 2:
        items = list(addresses.items())
        anchor_src, anchor_addr = items[0]
        fuzzy_cfg = rules.fuzzy_matching
        for other_src, other_addr in items[1:]:
            res = match_addresses(anchor_addr, other_addr)
            if res.score >= fuzzy_cfg.address_pass_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Address Match",
                        category="IDENTIFIER",
                        status=CheckStatus.PASS,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_addr, other_src: other_addr},
                        explanation=f"Addresses match within tolerance ({res.score:.1f}%).",
                    )
                )
            elif res.score >= fuzzy_cfg.address_review_low_threshold:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Address Match",
                        category="IDENTIFIER",
                        status=CheckStatus.AMBIGUOUS,
                        severity=IssueSeverity.LOW,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_addr, other_src: other_addr},
                        explanation=f"Address similarity in gray zone ({res.score:.1f}%).",
                        is_ambiguous=True,
                    )
                )
                add_ambiguity(
                    category="IDENTIFIER",
                    doc_ids=[anchor_src, other_src],
                    field_name="address",
                    left_val=anchor_addr,
                    right_val=other_addr,
                    similarity=res.score,
                    reason=f"Address fuzzy similarity {res.score:.1f}% may reflect formatting or branch vs HQ address.",
                    severity=IssueSeverity.LOW,
                )
            else:
                checks.append(
                    CrossDocumentCheck(
                        check_id=next_chk_id(),
                        check_name="Address Match",
                        category="IDENTIFIER",
                        status=CheckStatus.WARNING,
                        severity=IssueSeverity.MEDIUM,
                        similarity_score=res.score,
                        values_by_document={anchor_src: anchor_addr, other_src: other_addr},
                        explanation=f"Material address divergence ({res.score:.1f}% similarity).",
                    )
                )
                issues.append(
                    _make_issue(
                        counter,
                        rule_id="XDOC_ADDRESS_MISMATCH",
                        category="CROSS_DOCUMENT",
                        severity=IssueSeverity.MEDIUM,
                        related_document_ids=[anchor_src, other_src],
                        field_name="address",
                        expected_value=anchor_addr,
                        observed_value=other_addr,
                        message=f"Addresses differ significantly ({res.score:.1f}% similarity).",
                        requires_human_review=True,
                        recommended_action="Confirm registered office vs operational address proof.",
                    )
                )

    # 8. Financial cross-checks
    tol = rules.financial_tolerances

    def _compare_amounts(
        *,
        name: str,
        rule_id: str,
        field_name: str,
        left_pair: tuple[str, float],
        right_pair: tuple[str, float],
        warn_pct: float,
        fail_pct: float,
    ) -> None:
        l_src, l_val = left_pair
        r_src, r_val = right_pair
        var = _pct_variance(l_val, r_val)
        vals = {l_src: f"{l_val:,.2f}", r_src: f"{r_val:,.2f}"}
        if var <= warn_pct:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name=name,
                    category="FINANCIAL",
                    status=CheckStatus.PASS,
                    variance_pct=var,
                    values_by_document=vals,
                    explanation=f"Variance {var:.2f}% is within acceptable threshold ({warn_pct:.1f}%).",
                )
            )
        elif var <= fail_pct:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name=name,
                    category="FINANCIAL",
                    status=CheckStatus.AMBIGUOUS,
                    severity=IssueSeverity.MEDIUM,
                    variance_pct=var,
                    values_by_document=vals,
                    explanation=f"Moderate variance {var:.2f}% (between {warn_pct:.1f}% and {fail_pct:.1f}%).",
                    is_ambiguous=True,
                )
            )
            issues.append(
                _make_issue(
                    counter,
                    rule_id=f"{rule_id}_WARN",
                    category="FINANCIAL_RECONCILIATION",
                    severity=IssueSeverity.MEDIUM,
                    related_document_ids=[l_src, r_src],
                    field_name=field_name,
                    expected_value=f"variance <= {warn_pct:.1f}%",
                    observed_value=f"{var:.2f}%",
                    message=f"{name}: variance of {var:.2f}% requires contextual review.",
                    requires_human_review=True,
                    recommended_action="Reconcile timing differences, non-operating inflows, or GST-exempt sales.",
                )
            )
            add_ambiguity(
                category="FINANCIAL",
                doc_ids=[l_src, r_src],
                field_name=field_name,
                left_val=f"{l_src}={l_val:,.2f}",
                right_val=f"{r_src}={r_val:,.2f}",
                variance_pct=var,
                reason=f"{name} variance {var:.2f}% is in review band ({warn_pct:.1f}%-{fail_pct:.1f}%).",
                hint="Consider timing lags, cash sales, contra entries, or tax-exempt revenue.",
                severity=IssueSeverity.MEDIUM,
            )
        else:
            checks.append(
                CrossDocumentCheck(
                    check_id=next_chk_id(),
                    check_name=name,
                    category="FINANCIAL",
                    status=CheckStatus.FAIL,
                    severity=IssueSeverity.HIGH,
                    variance_pct=var,
                    values_by_document=vals,
                    explanation=f"Material mismatch of {var:.2f}% exceeds fail threshold ({fail_pct:.1f}%).",
                )
            )
            issues.append(
                _make_issue(
                    counter,
                    rule_id=f"{rule_id}_FAIL",
                    category="FINANCIAL_RECONCILIATION",
                    severity=IssueSeverity.HIGH,
                    related_document_ids=[l_src, r_src],
                    field_name=field_name,
                    expected_value=f"variance <= {fail_pct:.1f}%",
                    observed_value=f"{var:.2f}%",
                    message=f"{name}: major mismatch ({var:.2f}%) between documents.",
                    requires_human_review=True,
                    recommended_action="Escalate to credit officer and financial analyst for reconciliation.",
                )
            )

    if gstr1_vals and gstr3b_vals:
        _compare_amounts(
            name="GSTR-1 vs GSTR-3B Outward Taxable Value",
            rule_id="FIN_GSTR1_VS_3B",
            field_name="taxable_value",
            left_pair=gstr1_vals[0],
            right_pair=gstr3b_vals[0],
            warn_pct=tol.gstr1_vs_3b_mismatch_warn_pct,
            fail_pct=tol.gstr1_vs_3b_mismatch_fail_pct,
        )

    if gst_turnovers and bank_credits:
        _compare_amounts(
            name="GST Turnover vs Bank Credits",
            rule_id="FIN_GST_VS_BANK",
            field_name="turnover_vs_credits",
            left_pair=gst_turnovers[0],
            right_pair=bank_credits[0],
            warn_pct=tol.gst_vs_bank_mismatch_warn_pct,
            fail_pct=tol.gst_vs_bank_mismatch_fail_pct,
        )

    if gst_turnovers and itr_receipts:
        _compare_amounts(
            name="GST Turnover vs ITR Gross Receipts",
            rule_id="FIN_GST_VS_ITR",
            field_name="turnover_vs_gross_receipts",
            left_pair=gst_turnovers[0],
            right_pair=itr_receipts[0],
            warn_pct=tol.gst_vs_itr_mismatch_warn_pct,
            fail_pct=tol.gst_vs_itr_mismatch_fail_pct,
        )

    if fs_revenues and itr_receipts:
        _compare_amounts(
            name="Financial Statement Revenue vs ITR Gross Receipts",
            rule_id="FIN_FS_VS_ITR",
            field_name="revenue_vs_gross_receipts",
            left_pair=fs_revenues[0],
            right_pair=itr_receipts[0],
            warn_pct=tol.fs_vs_itr_revenue_warn_pct,
            fail_pct=tol.fs_vs_itr_revenue_fail_pct,
        )

    # Loan amount vs turnover sanity check
    req_amt = parse_amount(borrower.requested_amount_inr)
    ann_turnover = parse_amount(borrower.annual_turnover_ttm_inr)
    if req_amt and ann_turnover and ann_turnover > 0:
        ratio = req_amt / ann_turnover
        if ratio > tol.max_loan_to_turnover_ratio_warn:
            issues.append(
                _make_issue(
                    counter,
                    rule_id="FIN_LOAN_TO_TURNOVER_HIGH",
                    category="FINANCIAL_SANITY",
                    severity=IssueSeverity.LOW,
                    field_name="requested_amount_inr",
                    expected_value=f"<= {tol.max_loan_to_turnover_ratio_warn:.2f}x turnover",
                    observed_value=f"{ratio:.2f}x turnover",
                    message=f"Requested loan amount is {ratio:.2f}x declared annual turnover.",
                    recommended_action="Flag for Financial Analysis Agent affordability check.",
                )
            )

    return checks, issues, ambiguous, review_items
