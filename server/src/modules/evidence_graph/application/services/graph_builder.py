"""Explainable Evidence Graph Builder connecting source evidence to conclusions."""

from __future__ import annotations

from typing import Any


def build_evidence_graph(
    *,
    case_id: str,
    borrower: dict[str, Any],
    documents: list[dict[str, Any]],
    metrics: dict[str, Any],
    findings: list[dict[str, Any]],
    policy_evaluations: list[dict[str, Any]],
    proposal: dict[str, Any] | None,
    approval: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct nodes and directed edges for interactive frontend visualization."""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    b_id = str(borrower.get("borrower_id", "BORROWER"))
    nodes.append({"id": b_id, "type": "BORROWER", "label": borrower.get("business_name", b_id), "status": "VERIFIED"})
    nodes.append({"id": case_id, "type": "APPLICATION", "label": f"Case {case_id}", "status": "ACTIVE"})
    edges.append({"source": b_id, "target": case_id, "label": "SUBMITTED"})

    for doc in documents[:15]:
        d_id = str(doc.get("evidence_id") or doc.get("document_id"))
        nodes.append(
            {
                "id": d_id,
                "type": "DOCUMENT",
                "label": f"{doc.get('doc_type', 'Doc')} ({doc.get('status', doc.get('processing_status', 'OK'))})",
                "confidence": doc.get("ocr_confidence"),
            }
        )
        edges.append({"source": case_id, "target": d_id, "label": "HAS_EVIDENCE"})

    metric_node_id = f"METRIC_{case_id}"
    dscr_val = metrics.get("dscr_bank_verified")
    dscr_text = f"{dscr_val}x" if dscr_val is not None else "N/A"
    gst_gap_val = metrics.get("gst_vs_bank_mismatch_pct")
    gst_gap_text = str(gst_gap_val) if gst_gap_val is not None else "N/A"
    nodes.append(
        {
            "id": metric_node_id,
            "type": "FINANCIAL_METRICS",
            "label": f"DSCR: {dscr_text} | GST Gap: {gst_gap_text}",
        }
    )
    edges.append({"source": case_id, "target": metric_node_id, "label": "CALCULATED_FROM"})

    for f in findings[:10]:
        f_id = str(f.get("finding_id"))
        nodes.append(
            {
                "id": f_id,
                "type": "FINDING",
                "label": f"[{f.get('severity')}] {f.get('title')}",
                "severity": f.get("severity"),
            }
        )
        edges.append({"source": metric_node_id, "target": f_id, "label": "DETECTED"})

    failed_policies = [p for p in policy_evaluations if p.get("result") in ("FAIL", "DATA_MISSING")][:10]
    for p in failed_policies:
        p_id = str(p.get("policy_id"))
        nodes.append(
            {
                "id": p_id,
                "type": "POLICY",
                "label": f"{p_id}: {p.get('parameter')} ({p.get('result')})",
                "severity": p.get("severity"),
            }
        )
        edges.append({"source": metric_node_id, "target": p_id, "label": "EVALUATED_AGAINST"})

    if proposal:
        prp_id = str(proposal.get("proposal_id", f"PRP_{case_id}"))
        nodes.append(
            {
                "id": prp_id,
                "type": "LOAN_PROPOSAL",
                "label": f"INR {float(proposal.get('recommended_amount_inr', 0)):,.0f} @ {proposal.get('illustrative_rate_pct')}%",
            }
        )
        edges.append({"source": metric_node_id, "target": prp_id, "label": "SIZED_FOR"})

    if approval:
        app_id = str(approval.get("approval_id"))
        nodes.append(
            {
                "id": app_id,
                "type": "OFFICER_DECISION",
                "label": f"Officer Decision: {approval.get('decision')}",
            }
        )
        edges.append({"source": prp_id if proposal else case_id, "target": app_id, "label": "DECIDED_BY_HUMAN"})

    return {"case_id": case_id, "nodes": nodes, "edges": edges}
