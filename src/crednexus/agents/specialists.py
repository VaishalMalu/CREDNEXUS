"""Specialized CredNexus Underwriting Agents (Agno-compatible A2A implementations)."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.base import BaseUnderwritingAgent, _hash_payload
from crednexus.modules.cam_generation.application.services.cam_builder import build_cam_payload
from crednexus.modules.credit_risk.application.services.risk_engine import assess_credit_risk
from crednexus.modules.financial_engine.application.services.calculator import compute_case_financial_metrics
from crednexus.modules.fraud_investigation.application.services.fraud_detector import investigate_transactions
from crednexus.modules.loan_structuring.application.services.structuring_engine import propose_loan_structure
from crednexus.modules.policy_compliance.application.services.policy_engine import evaluate_policies
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    AgentFindingDTO,
    FindingSeverity,
    SharedCaseBlackboard,
)


class DocumentIntelligenceAgent(BaseUnderwritingAgent):
    agent_id = "AGT_DOC_01"
    agent_name = "document_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        docs = context.get("documents", [])
        gaps = context.get("evidence_gaps", [])
        missing_docs = [d for d in docs if str(d.get("status", d.get("processing_status", ""))).lower() in ("missing", "partial", "pending")]

        findings: list[AgentFindingDTO] = []
        if missing_docs:
            findings.append(
                AgentFindingDTO(
                    finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                    agent_name=self.agent_name,
                    category="DOCUMENT_COMPLETENESS",
                    severity=FindingSeverity.MEDIUM,
                    confidence=0.95,
                    title=f"{len(missing_docs)} document(s) pending or partial",
                    explanation="Some required borrower documents are missing, partial, or pending verification.",
                    source_document_refs=[str(d.get("doc_type", "DOC")) for d in missing_docs[:5]],
                    recommended_action="Raise evidence request to borrower for missing/partial documents.",
                )
            )

        blackboard.documents = docs
        blackboard.evidence_gaps = gaps
        ended_at = datetime.now(UTC)
        out = {"total_documents": len(docs), "missing_or_partial": len(missing_docs)}
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.95,
            findings=findings,
            evidence_references=[str(d.get("evidence_id") or d.get("document_id")) for d in docs[:10]],
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_pymupdf",
            model_name="pymupdf-extractor-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(out),
        )


class CashFlowAnalysisAgent(BaseUnderwritingAgent):
    agent_id = "AGT_CASH_02"
    agent_name = "cashflow_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        metrics = compute_case_financial_metrics(
            borrower=context["borrower"],
            transactions=context.get("transactions", []),
            gst_returns=context.get("gst_returns", []),
            itr_records=context.get("itr_records", []),
            financial_statements=context.get("financial_statements", []),
            bureau_record=context.get("bureau"),
        )
        blackboard.financial_metrics = metrics

        det_summary = (
            f"Annualised bank credits: INR {metrics['annualised_bank_credits_inr']:,.2f}; "
            f"DSCR: {metrics['dscr_bank_verified']}x; FOIR: {metrics['foir']}; "
            f"GST vs Bank mismatch: {metrics['gst_vs_bank_mismatch_pct']}."
        )
        llm_resp = await self.llm_router.generate_explanation(
            system_prompt="You are a senior MSME cash-flow analyst. Explain these verified metrics concisely without altering numbers.",
            user_prompt=det_summary,
            deterministic_summary=det_summary,
        )

        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED if llm_resp.fallback_level == "primary" else AgentExecutionStatus.FALLBACK_APPLIED,
            confidence=0.92,
            output_payload={"metrics": metrics, "narrative": llm_resp.content},
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=llm_resp.provider,
            model_name=llm_resp.model,
            fallback_level=llm_resp.fallback_level,
            tokens_in=llm_resp.tokens_in,
            tokens_out=llm_resp.tokens_out,
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(metrics),
        )


class FraudInvestigationAgent(BaseUnderwritingAgent):
    agent_id = "AGT_FRAUD_03"
    agent_name = "fraud_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        fraud_res = investigate_transactions(
            case_id=request.case_id,
            transactions=context.get("transactions", []),
            metrics=blackboard.financial_metrics,
        )
        blackboard.financial_metrics["roundtrip_share_detected"] = fraud_res["roundtrip_share_detected"]
        blackboard.fraud_findings = fraud_res["findings"]
        context["transaction_relationships"] = fraud_res["relationships"]

        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.88,
            findings=fraud_res["findings"],
            output_payload={
                "roundtrip_share_detected": fraud_res["roundtrip_share_detected"],
                "relationships_count": len(fraud_res["relationships"]),
            },
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_graph",
            model_name="txn-graph-detector-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload({"rt": fraud_res["roundtrip_share_detected"]}),
        )


class CreditRiskAgent(BaseUnderwritingAgent):
    agent_id = "AGT_RISK_04"
    agent_name = "credit_risk_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        risk = assess_credit_risk(
            borrower=context["borrower"],
            bureau=context.get("bureau"),
            metrics=blackboard.financial_metrics,
            fraud_summary={"roundtrip_share_detected": blackboard.financial_metrics.get("roundtrip_share_detected", 0.0)},
            sector_benchmark=context.get("sector_benchmark"),
        )
        blackboard.risk_assessment = risk
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.90,
            output_payload=risk,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_scoring",
            model_name="risk-scorecard-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(risk),
        )


class PolicyComplianceAgent(BaseUnderwritingAgent):
    agent_id = "AGT_POL_05"
    agent_name = "policy_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        borrower = context["borrower"]
        kyc = context.get("kyc") or {}
        bureau = context.get("bureau") or {}
        udyam = context.get("udyam") or {}

        params: dict[str, Any] = {
            **blackboard.financial_metrics,
            "kyc_overall_status": kyc.get("kyc_overall_status"),
            "sanctions_screen_result": kyc.get("sanctions_screen_result"),
            "promoter_bureau_score": bureau.get("promoter_bureau_score"),
            "max_dpd_12m": bureau.get("max_dpd_12m"),
            "written_off_flag": bureau.get("written_off_flag"),
            "vintage_years": borrower.get("vintage_years"),
            "udyam_status": udyam.get("registration_status"),
            "requested_amount_inr": borrower.get("requested_amount_inr"),
            "risk_grade": blackboard.risk_assessment.get("risk_grade"),
        }
        evals = evaluate_policies(
            case_id=request.case_id,
            borrower_id=request.borrower_id,
            policies=context.get("policies", []),
            parameter_values=params,
        )
        blackboard.policy_evaluations = evals
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=1.0,
            output_payload={
                "total": len(evals),
                "hard_stops": sum(1 for e in evals if e["result"] == "FAIL" and "Hard stop" in e["severity"]),
            },
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_rules",
            model_name="policy-engine-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload({"count": len(evals)}),
        )


class LoanStructuringAgent(BaseUnderwritingAgent):
    agent_id = "AGT_STR_06"
    agent_name = "loan_structuring_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        proposal = propose_loan_structure(
            case_id=request.case_id,
            borrower=context["borrower"],
            metrics=blackboard.financial_metrics,
            risk_assessment=blackboard.risk_assessment,
            policy_evaluations=blackboard.policy_evaluations,
        )
        blackboard.loan_proposal = proposal
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.93,
            output_payload=proposal,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_pricing",
            model_name="loan-structurer-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(proposal),
        )


class CamGenerationAgent(BaseUnderwritingAgent):
    agent_id = "AGT_CAM_07"
    agent_name = "cam_agent"

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        borrower = context["borrower"]
        det_narrative = (
            f"Underwriting appraisal for {borrower.get('business_name')} ({borrower.get('sector')}). "
            f"Risk Grade: {blackboard.risk_assessment.get('risk_grade')} "
            f"(Score: {blackboard.risk_assessment.get('risk_score')}/100). "
            f"Bank-verified DSCR: {blackboard.financial_metrics.get('dscr_bank_verified')}x. "
            f"Proposed structure: INR {float(blackboard.loan_proposal.get('recommended_amount_inr') or 0):,.2f} "
            f"for {blackboard.loan_proposal.get('recommended_tenure_months')} months."
        )
        llm_resp = await self.llm_router.generate_explanation(
            system_prompt="You are an MSME credit underwriter writing a concise executive summary for a Credit Appraisal Memo.",
            user_prompt=det_narrative,
            deterministic_summary=det_narrative,
        )
        cam = build_cam_payload(
            case_id=request.case_id,
            borrower=borrower,
            kyc=context.get("kyc"),
            bureau=context.get("bureau"),
            metrics=blackboard.financial_metrics,
            findings=[f.model_dump() for f in blackboard.fraud_findings],
            policy_evaluations=blackboard.policy_evaluations,
            risk_assessment=blackboard.risk_assessment,
            proposal=blackboard.loan_proposal,
            evidence_gaps=blackboard.evidence_gaps,
            narrative_summary=llm_resp.content,
        )
        blackboard.cam_summary = cam
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED if llm_resp.fallback_level == "primary" else AgentExecutionStatus.FALLBACK_APPLIED,
            confidence=0.94,
            output_payload={"cam_id": cam["cam_id"], "ai_recommendation": cam["ai_recommendation"]},
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=llm_resp.provider,
            model_name=llm_resp.model,
            fallback_level=llm_resp.fallback_level,
            tokens_in=llm_resp.tokens_in,
            tokens_out=llm_resp.tokens_out,
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload({"cam_id": cam["cam_id"]}),
        )
