"""Credit Appraisal Memo (CAM) Builder and PDF Generator using ReportLab."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from crednexus.shared.config import get_settings


def build_cam_payload(
    *,
    case_id: str,
    borrower: dict[str, Any],
    kyc: dict[str, Any] | None,
    bureau: dict[str, Any] | None,
    metrics: dict[str, Any],
    findings: list[dict[str, Any]],
    policy_evaluations: list[dict[str, Any]],
    risk_assessment: dict[str, Any],
    proposal: dict[str, Any],
    evidence_gaps: list[dict[str, Any]],
    narrative_summary: str,
) -> dict[str, Any]:
    hard_stops = [p for p in policy_evaluations if p.get("result") == "FAIL" and "Hard stop" in str(p.get("severity"))]
    soft_fails = [p for p in policy_evaluations if p.get("result") == "FAIL" and "Soft" in str(p.get("severity"))]
    missing_data = [p for p in policy_evaluations if p.get("result") == "DATA_MISSING"]

    ai_recommendation = (
        "REFER / HOLD (Hard policy stop present)"
        if hard_stops
        else ("CONDITIONAL RECOMMEND (Pending soft-flag review)" if soft_fails or evidence_gaps else "RECOMMEND FOR OFFICER APPROVAL")
    )

    return {
        "cam_id": f"CAM_{uuid.uuid4().hex[:10].upper()}",
        "case_id": case_id,
        "generated_at": datetime.now(UTC).isoformat(),
        "executive_summary": narrative_summary,
        "ai_recommendation": ai_recommendation,
        "borrower_profile": {
            "borrower_id": borrower.get("borrower_id"),
            "business_name": borrower.get("business_name"),
            "constitution": borrower.get("constitution"),
            "sector": borrower.get("sector"),
            "state": borrower.get("state"),
            "vintage_years": borrower.get("vintage_years"),
            "msme_category": borrower.get("msme_category"),
            "requested_amount_inr": borrower.get("requested_amount_inr"),
            "requested_tenure_months": borrower.get("requested_tenure_months"),
        },
        "kyc_summary": kyc or {"status": "DATA_MISSING"},
        "bureau_summary": bureau or {"status": "DATA_MISSING"},
        "financial_metrics": metrics,
        "risk_assessment": risk_assessment,
        "policy_summary": {
            "total_evaluated": len(policy_evaluations),
            "passed": sum(1 for p in policy_evaluations if p.get("result") == "PASS"),
            "hard_stops": hard_stops,
            "soft_flags": soft_fails,
            "data_missing": missing_data,
        },
        "fraud_and_investigation_findings": findings,
        "outstanding_evidence_gaps": evidence_gaps,
        "loan_proposal": proposal,
        "human_decision_section": {
            "status": "PENDING_CREDIT_OFFICER_DECISION",
            "note": "AI recommends; only an authorized human Credit Officer may approve, reject, or return this case.",
        },
    }


def render_cam_pdf(cam_payload: dict[str, Any]) -> str:
    """Render a professional Credit Appraisal Memo PDF and return the file path."""
    settings = get_settings()
    settings.cam_output_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = settings.cam_output_dir / f"{cam_payload['case_id']}_{cam_payload['cam_id']}.pdf"

    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, title=f"CredNexus CAM - {cam_payload['case_id']}")
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph("<b>CREDNEXUS CREDIT APPRAISAL MEMO (CAM)</b>", styles["Title"]))
    story.append(Paragraph(f"Case ID: {cam_payload['case_id']} | CAM ID: {cam_payload['cam_id']}", styles["Normal"]))
    story.append(Paragraph(f"AI Recommendation: <b>{cam_payload['ai_recommendation']}</b>", styles["Heading3"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>1. Executive Summary</b>", styles["Heading2"]))
    story.append(Paragraph(cam_payload["executive_summary"], styles["Normal"]))
    story.append(Spacer(1, 10))

    bp = cam_payload["borrower_profile"]
    story.append(Paragraph("<b>2. Borrower & Loan Request</b>", styles["Heading2"]))
    bp_rows = [
        ["Business Name", str(bp.get("business_name", "")), "Borrower ID", str(bp.get("borrower_id", ""))],
        ["Sector", str(bp.get("sector", "")), "Vintage (Yrs)", str(bp.get("vintage_years", ""))],
        ["Requested Amount", f"INR {float(bp.get('requested_amount_inr') or 0):,.2f}", "Tenure", f"{bp.get('requested_tenure_months')} months" if bp.get("requested_tenure_months") else "Not specified in application"],
    ]
    t1 = Table(bp_rows, colWidths=[110, 150, 100, 140])
    t1.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke)]))
    story.append(t1)
    story.append(Spacer(1, 10))

    fm = cam_payload["financial_metrics"]
    story.append(Paragraph("<b>3. Deterministic Financial & Reconciliation Summary</b>", styles["Heading2"]))
    dscr_val = fm.get("dscr_bank_verified")
    dscr_display = f"{dscr_val}x" if dscr_val is not None else "N/A"
    foir_val = fm.get("foir")
    foir_display = str(foir_val) if foir_val is not None else "N/A"
    gst_gap_val = fm.get("gst_vs_bank_mismatch_pct")
    gst_gap_display = str(gst_gap_val) if gst_gap_val is not None else "N/A"

    fm_rows = [
        ["Metric", "Value", "Metric", "Value"],
        ["Bank Credits (Annualised)", f"INR {float(fm.get('annualised_bank_credits_inr') or 0):,.2f}", "DSCR (Bank Verified)", dscr_display],
        ["GST Turnover (GSTR-3B)", f"INR {float(fm.get('gst_turnover_inr') or 0):,.2f}", "FOIR", foir_display],
        ["GST vs Bank Mismatch", gst_gap_display, "Cheque Bounces (12m)", f"{fm.get('bounce_count_12m', 0)}"],
    ]
    t2 = Table(fm_rows, colWidths=[130, 120, 130, 120])
    t2.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    story.append(t2)
    story.append(Spacer(1, 10))

    prp = cam_payload["loan_proposal"]
    story.append(Paragraph("<b>4. Proposed Loan Structure (Illustrative)</b>", styles["Heading2"]))
    story.append(
        Paragraph(
            f"Recommended Amount: INR {float(prp.get('recommended_amount_inr') or 0):,.2f} | "
            f"Tenure: {prp.get('recommended_tenure_months')} months | "
            f"Illustrative Rate: {prp.get('illustrative_rate_pct')}% p.a. | "
            f"Estimated EMI: INR {float(prp.get('estimated_emi_inr') or 0):,.2f}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>5. Governance & Human Approval</b>", styles["Heading2"]))
    story.append(
        Paragraph(
            "Prepared by CredNexus Multi-Agent Desk. All financial metrics are deterministically calculated. "
            "Final sanction decision requires explicit Credit Officer approval.",
            styles["Italic"],
        )
    )

    doc.build(story)
    return str(Path(pdf_path))
