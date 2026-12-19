"""Deterministic Fraud & Transaction Graph Investigation Engine.

Distinguishes suspicious indicators from verified fraud and links every finding
to exact transaction IDs and document references.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date
from typing import Any

from crednexus.shared.contracts.agent_contract import AgentFindingDTO, FindingSeverity


def _parse_date(val: Any) -> date | None:
    if isinstance(val, date):
        return val
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def investigate_transactions(
    *,
    case_id: str,
    transactions: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> dict[str, Any]:
    """Detect circular/round-trip flows, duplicate transactions, round-number spikes,
    and cheque-return clusters.
    """
    findings: list[AgentFindingDTO] = []
    relationships: list[dict[str, Any]] = []

    by_counterparty: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_duplicates: dict[tuple[str, str, float, float], list[str]] = defaultdict(list)
    round_amount_txns: list[str] = []
    bounce_txns: list[str] = []

    total_credits = float(metrics.get("total_credits_inr") or 0.0)

    for txn in transactions:
        tid = str(txn.get("txn_id", ""))
        cp = str(txn.get("counterparty") or "").strip()
        dt_str = str(txn.get("txn_date") or "")
        credit = float(txn.get("credit") or 0.0)
        debit = float(txn.get("debit") or 0.0)

        if cp and cp.lower() not in {"cash", "self", "unknown", ""}:
            by_counterparty[cp].append(txn)

        seen_duplicates[(dt_str, cp, credit, debit)].append(tid)

        amt = max(credit, debit)
        if amt >= 100000 and amt % 50000 == 0:
            round_amount_txns.append(tid)

        if int(txn.get("is_cheque_return") or 0) == 1:
            bounce_txns.append(tid)

    # 1. Circular / Round-trip flow detection (same counterparty credit & debit within 3 days at ~equal amount)
    roundtrip_credit_sum = 0.0
    roundtrip_txn_ids: list[str] = []

    for cp, txns in by_counterparty.items():
        credits = [t for t in txns if float(t.get("credit") or 0) >= 25000]
        debits = [t for t in txns if float(t.get("debit") or 0) >= 25000]
        for c in credits:
            c_amt = float(c.get("credit") or 0)
            c_dt = _parse_date(c.get("txn_date"))
            if not c_dt:
                continue
            for d in debits:
                d_amt = float(d.get("debit") or 0)
                d_dt = _parse_date(d.get("txn_date"))
                if not d_dt:
                    continue
                days_apart = abs((d_dt - c_dt).days)
                if days_apart <= 3 and min(c_amt, d_amt) / max(c_amt, d_amt) >= 0.90:
                    c_id = str(c.get("txn_id"))
                    d_id = str(d.get("txn_id"))
                    roundtrip_credit_sum += c_amt
                    roundtrip_txn_ids.extend([c_id, d_id])
                    relationships.append(
                        {
                            "relationship_id": f"REL_{uuid.uuid4().hex[:10].upper()}",
                            "source_txn_id": c_id,
                            "target_txn_id": d_id,
                            "counterparty": cp,
                            "relationship_type": "CIRCULAR_ROUNDTRIP_CANDIDATE",
                            "amount_inr": round(c_amt, 2),
                            "days_apart": days_apart,
                            "suspicion_score": 0.88,
                        }
                    )

    roundtrip_share = round(roundtrip_credit_sum / total_credits, 4) if total_credits > 0 else 0.0
    unique_rt_txns = list(dict.fromkeys(roundtrip_txn_ids))

    if unique_rt_txns:
        sev = FindingSeverity.CRITICAL if roundtrip_share >= 0.10 else FindingSeverity.HIGH
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="fraud_agent",
                category="CIRCULAR_FUND_MOVEMENT",
                severity=sev,
                confidence=0.86,
                title=f"Potential circular fund movement ({roundtrip_share * 100:.1f}% of credits)",
                explanation=(
                    f"Detected {len(relationships)} same-counterparty credit/debit pairs within 1-3 days "
                    f"at >=90% matching amounts totaling INR {roundtrip_credit_sum:,.2f}. "
                    "Requires credit officer review and invoice verification before any fraud conclusion."
                ),
                related_transaction_ids=unique_rt_txns[:20],
                source_document_refs=["BANK_STATEMENT"],
                recommended_action="Request underlying tax invoices, e-way bills, and counterparty relationship disclosure.",
            )
        )

    # 2. Duplicate transactions
    dup_ids: list[str] = []
    for key, ids in seen_duplicates.items():
        if len(ids) > 1 and max(key[2], key[3]) > 0:
            dup_ids.extend(ids)
    if dup_ids:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="fraud_agent",
                category="DUPLICATE_TRANSACTIONS",
                severity=FindingSeverity.MEDIUM,
                confidence=0.78,
                title=f"{len(dup_ids)} potentially duplicate transaction entries detected",
                explanation="Identical date, counterparty, and amount entries observed in bank statement.",
                related_transaction_ids=dup_ids[:20],
                source_document_refs=["BANK_STATEMENT"],
                recommended_action="Verify original bank statement PDF against duplicate lines.",
            )
        )

    # 3. Cheque returns
    if len(bounce_txns) > 3:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="fraud_agent",
                category="CHEQUE_RETURN_CLUSTER",
                severity=FindingSeverity.MEDIUM,
                confidence=0.95,
                title=f"Elevated cheque/ECS return count ({len(bounce_txns)} in 12 months)",
                explanation="Frequent inward/outward cheque returns indicate liquidity stress or payment discipline risk.",
                related_transaction_ids=bounce_txns[:20],
                source_document_refs=["BANK_STATEMENT"],
                recommended_action="Request borrower explanation letter and recent 3-month CC/OD conduct.",
            )
        )

    # 4. Undisclosed liabilities
    undisclosed_pct = float(metrics.get("undisclosed_liab_pct") or 0.0)
    if undisclosed_pct >= 0.25:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="fraud_agent",
                category="UNDISCLOSED_LIABILITIES",
                severity=FindingSeverity.HIGH,
                confidence=0.90,
                title=f"Undisclosed debt indicator ({undisclosed_pct * 100:.1f}% gap vs financials)",
                explanation="Bureau outstanding exceeds debt declared on submitted financial statements by >=25%.",
                related_transaction_ids=[],
                source_document_refs=["BUREAU_REPORT", "FINANCIAL_STATEMENTS"],
                recommended_action="Request sanction letters and repayment schedules for all active facilities.",
            )
        )

    # 5. GST vs Bank mismatch
    gst_gap = metrics.get("gst_vs_bank_mismatch_pct")
    if gst_gap is not None and abs(float(gst_gap)) > 0.15:
        sev = FindingSeverity.HIGH if abs(float(gst_gap)) > 0.30 else FindingSeverity.MEDIUM
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="fraud_agent",
                category="GST_BANK_TURNOVER_MISMATCH",
                severity=sev,
                confidence=0.88,
                title=f"GST vs Bank credits mismatch ({abs(float(gst_gap)) * 100:.1f}%)",
                explanation="Annualised bank statement credits diverge significantly from GSTR-3B outward taxable turnover.",
                related_transaction_ids=[],
                source_document_refs=["BANK_STATEMENT", "GST_RETURNS"],
                recommended_action="Request sales ledger, e-invoice register, and GSTR-3B reconciliation.",
            )
        )

    # 6. Counterparty Concentration & Automated Query-to-Borrower Checklist
    cp_credits = sorted(
        ((cp, sum(float(t.get("credit") or 0.0) for t in cp_txns)) for cp, cp_txns in by_counterparty.items()),
        key=lambda x: x[1],
        reverse=True,
    )
    top2_sum = sum(amt for _, amt in cp_credits[:2])
    top2_concentration_pct = round(top2_sum / total_credits, 4) if total_credits > 0 else 0.0
    if len(transactions) >= 3 and top2_concentration_pct > 0.50:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="fraud_agent",
                category="COUNTERPARTY_CONCENTRATION",
                severity=FindingSeverity.MEDIUM,
                confidence=0.86,
                title=f"High buyer concentration ({top2_concentration_pct * 100:.1f}% from top 2 counterparties)",
                explanation="Over 50% of bank credits originate from two counterparties, elevating dependency risk.",
                related_transaction_ids=[],
                source_document_refs=["BANK_STATEMENT"],
                recommended_action="Obtain top buyer contracts/invoices and confirm diversification plan.",
            )
        )

    borrower_queries: list[dict[str, Any]] = []
    for rel in relationships[:3]:
        borrower_queries.append(
            {
                "query_id": f"QRY_{uuid.uuid4().hex[:8].upper()}",
                "category": "CLARIFICATION_NEEDED",
                "related_txn_id": rel["source_txn_id"],
                "prompt": (
                    f"Please explain the INR {rel['amount_inr']:,.0f} round-trip transfer with "
                    f"{rel['counterparty']} ({rel['source_txn_id']} / {rel['target_txn_id']}) within {rel['days_apart']} day(s)."
                ),
            }
        )
    if bounce_txns:
        borrower_queries.append(
            {
                "query_id": f"QRY_{uuid.uuid4().hex[:8].upper()}",
                "category": "CLARIFICATION_NEEDED",
                "related_txn_id": bounce_txns[0],
                "prompt": f"Please clarify the reason for {len(bounce_txns)} cheque/NACH return(s) (e.g., {bounce_txns[0]}).",
            }
        )

    return {
        "roundtrip_share_detected": roundtrip_share,
        "roundtrip_credit_sum_inr": round(roundtrip_credit_sum, 2),
        "round_amount_txn_count": len(round_amount_txns),
        "bounce_count_12m": len(bounce_txns),
        "top2_counterparty_concentration_pct": top2_concentration_pct,
        "borrower_queries": borrower_queries,
        "relationships": relationships,
        "findings": findings,
    }
