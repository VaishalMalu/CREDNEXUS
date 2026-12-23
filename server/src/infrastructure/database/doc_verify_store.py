"""Consolidated Supabase & in-memory persistence store for `doc_verify`."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from agents.doc_verify.schemas import (
    ApplicationContext,
    BorrowerProfile,
    CompletenessSummary,
    CrossDocumentCheck,
    DocumentRecord,
    DocumentVerificationSummary,
    ExtractedFieldRecord,
    FinancialAnalysisHandoff,
    HumanReviewItem,
    LLMReasoningReport,
    ReviewResolutionRequest,
    VerificationDecision,
    VerificationIssue,
    VerificationResult,
)
from infrastructure.audit import AuditEvent
from infrastructure.database.supabase import SupabaseRestClient
from infrastructure.exceptions import ApplicationNotFoundError, ReviewItemNotFoundError
from infrastructure.security.output_guard import DEFAULT_EXTERNAL_NOTICE


class SupabaseDocVerifyStore:
    """Read-only access to CredNexus source tables + idempotent writes to verification tables."""

    def __init__(self, client: SupabaseRestClient) -> None:
        self._db = client

    async def get_application_context(self, application_id: str) -> ApplicationContext:
        app_rows = await self._db.select(
            "loan_applications", {"case_id": f"eq.{application_id}", "limit": 1}
        )
        if not app_rows:
            raise ApplicationNotFoundError(
                f"Application '{application_id}' not found in `loan_applications`.",
                details={"application_id": application_id},
            )
        app_row = app_rows[0]
        borrower_id = str(app_row["borrower_id"])

        (
            borrower_rows,
            business_rows,
            kyc_rows,
            udyam_rows,
            doc_rows,
            extracted_rows,
            gst_rows,
            itr_rows,
            fs_rows,
        ) = await asyncio.gather(
            self._db.select("borrowers", {"borrower_id": f"eq.{borrower_id}", "limit": 1}),
            self._db.select("businesses", {"borrower_id": f"eq.{borrower_id}", "limit": 1}, optional=True),
            self._db.select("kyc_records", {"borrower_id": f"eq.{borrower_id}", "limit": 1}, optional=True),
            self._db.select("udyam_records", {"borrower_id": f"eq.{borrower_id}", "limit": 1}, optional=True),
            self._db.select("documents", {"case_id": f"eq.{application_id}"}),
            self._db.select("extracted_data", {"case_id": f"eq.{application_id}"}, optional=True),
            self._db.select("gst_returns", {"borrower_id": f"eq.{borrower_id}"}, optional=True),
            self._db.select("itr_records", {"borrower_id": f"eq.{borrower_id}"}, optional=True),
            self._db.select("financial_statements", {"borrower_id": f"eq.{borrower_id}"}, optional=True),
        )
        if not borrower_rows:
            raise ApplicationNotFoundError(
                f"Borrower '{borrower_id}' for application '{application_id}' not found."
            )

        b = borrower_rows[0]
        biz = business_rows[0] if business_rows else {}
        kyc = kyc_rows[0] if kyc_rows else {}
        udyam = udyam_rows[0] if udyam_rows else {}

        borrower = BorrowerProfile(
            borrower_id=borrower_id,
            business_name=str(b.get("business_name") or biz.get("legal_name") or ""),
            legal_name=biz.get("legal_name") or b.get("business_name"),
            constitution=str(b.get("constitution") or "Proprietorship"),
            owner_name=b.get("owner_name"),
            pan_number=kyc.get("pan_synthetic"),
            pan_masked=kyc.get("pan_masked") or biz.get("pan_masked"),
            gstin_masked=biz.get("gstin_masked"),
            udyam_number=udyam.get("udyam_number") or biz.get("udyam_number"),
            aadhaar_masked=kyc.get("aadhaar_masked"),
            sector=b.get("sector"),
            state=b.get("state"),
            district=b.get("district"),
            pin_code=b.get("pin_code"),
            business_address=b.get("business_address"),
            registered_address=biz.get("registered_address"),
            contact_email=b.get("contact_email"),
            contact_phone=b.get("contact_phone"),
            incorporation_date=biz.get("incorporation_date") or udyam.get("date_of_incorporation"),
            annual_turnover_ttm_inr=b.get("annual_turnover_ttm_inr"),
            requested_amount_inr=app_row.get("requested_amount_inr") or b.get("requested_amount_inr"),
            requested_tenure_months=app_row.get("requested_tenure_months") or b.get("requested_tenure_months"),
            application_date=app_row.get("application_date") or b.get("application_date"),
            loan_product=app_row.get("product_code") or b.get("loan_product"),
            kyc_overall_status=kyc.get("kyc_overall_status"),
        )

        doc_ids = [str(d["document_id"]) for d in doc_rows if d.get("document_id")]
        version_map: dict[str, dict[str, Any]] = {}
        evidence_by_doc: dict[str, list[dict[str, Any]]] = {}
        if doc_ids:
            in_filter = f"in.({','.join(doc_ids)})"
            ver_rows, ev_rows = await asyncio.gather(
                self._db.select("document_versions", {"document_id": in_filter}, optional=True),
                self._db.select("document_field_evidence", {"document_id": in_filter}, optional=True),
            )
            for vr in ver_rows:
                did = str(vr.get("document_id"))
                prev = version_map.get(did)
                if prev is None or int(vr.get("version_number") or 0) >= int(prev.get("version_number") or 0):
                    version_map[did] = vr
            for ev in ev_rows:
                evidence_by_doc.setdefault(str(ev.get("document_id")), []).append(ev)

        fields_by_doc: dict[str, list[ExtractedFieldRecord]] = {}
        for er in extracted_rows:
            did = str(er.get("document_id"))
            fields_by_doc.setdefault(did, []).append(
                ExtractedFieldRecord(
                    field_name=str(er.get("field_name") or ""),
                    field_value=er.get("field_value"),
                    numeric_value=er.get("numeric_value"),
                    reporting_period=er.get("reporting_period"),
                    source_page=er.get("source_page"),
                    confidence=er.get("confidence"),
                    needs_manual_review=bool(er.get("needs_manual_review", False)),
                )
            )
        for did, ev_list in evidence_by_doc.items():
            seen = {f.field_name.lower() for f in fields_by_doc.get(did, [])}
            for ev in ev_list:
                fname = str(ev.get("field_name") or "")
                if fname.lower() in seen:
                    continue
                fields_by_doc.setdefault(did, []).append(
                    ExtractedFieldRecord(
                        field_name=fname,
                        field_value=ev.get("original_text"),
                        normalized_value=ev.get("normalized_value"),
                        source_page=ev.get("page_number"),
                        confidence=ev.get("field_confidence"),
                        bbox=ev.get("bbox"),
                        missing_reason=ev.get("missing_reason"),
                    )
                )

        documents = [
            DocumentRecord(
                document_id=str(d["document_id"]),
                application_id=application_id,
                borrower_id=borrower_id,
                doc_type=str(d.get("doc_type") or "UNKNOWN"),
                detected_doc_type=d.get("detected_doc_type"),
                file_name=str(d.get("file_name") or ""),
                mime_type=d.get("mime_type"),
                file_size_bytes=d.get("file_size_bytes"),
                storage_uri=d.get("storage_uri"),
                current_version=int(d.get("current_version") or 1),
                page_count=(version_map.get(str(d["document_id"])) or {}).get("page_count"),
                observed_pages=sorted(
                    {f.source_page for f in fields_by_doc.get(str(d["document_id"]), []) if f.source_page}
                ),
                processing_status=str(d.get("processing_status") or "EXTRACTED"),
                ocr_confidence=d.get("ocr_confidence"),
                ocr_engine=d.get("ocr_engine"),
                model_version=d.get("model_version"),
                sha256=d.get("sha256") or (version_map.get(str(d["document_id"])) or {}).get("sha256"),
                is_duplicate=bool(d.get("is_duplicate", False)),
                extracted_payload=d.get("extracted_payload") if isinstance(d.get("extracted_payload"), dict) else {},
                extracted_fields=fields_by_doc.get(str(d["document_id"]), []),
                uploaded_at=d.get("uploaded_at"),
            )
            for d in doc_rows
        ]
        return ApplicationContext(
            application_id=application_id,
            borrower=borrower,
            documents=documents,
            existing_gst_returns=gst_rows,
            existing_itr_records=itr_rows,
            existing_financial_statements=fs_rows,
            metadata={"application_status": app_row.get("status"), "current_stage": app_row.get("current_stage")},
        )

    def _hydrate(
        self, row: dict[str, Any], issue_rows: list[dict[str, Any]], review_rows: list[dict[str, Any]]
    ) -> VerificationResult:
        llm_raw = row.get("llm_reasoning_summary") or {}
        return VerificationResult(
            verification_id=str(row["verification_id"]),
            application_id=str(row["application_id"]),
            borrower_id=str(row["borrower_id"]),
            idempotency_key=str(row["idempotency_key"]),
            ruleset_version=str(row["ruleset_version"]),
            decision=VerificationDecision(row["decision"]),
            financial_analysis_ready=bool(row.get("financial_analysis_ready", False)),
            readiness_reason=str(row.get("readiness_reason") or ""),
            overall_confidence=float(row.get("overall_confidence") or 0.0),
            total_documents=int(row.get("total_documents") or 0),
            valid_documents=int(row.get("valid_documents") or 0),
            issue_counts=row.get("issue_counts") or {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
            document_summaries=[
                DocumentVerificationSummary.model_validate(s) for s in (row.get("document_summaries") or [])
            ],
            completeness_summary=CompletenessSummary.model_validate(row.get("completeness_summary") or {}),
            issues=[
                VerificationIssue(
                    issue_id=str(i["issue_id"]),
                    rule_id=str(i["rule_id"]),
                    category=str(i["category"]),
                    severity=i["severity"],
                    document_id=i.get("document_id"),
                    related_document_ids=i.get("related_document_ids") or [],
                    field_name=i.get("field_name"),
                    expected_value=i.get("expected_value"),
                    observed_value=i.get("observed_value"),
                    message=str(i["message"]),
                    is_deterministic=bool(i.get("is_deterministic", True)),
                    requires_human_review=bool(i.get("requires_human_review", False)),
                    llm_analysis=i.get("llm_analysis"),
                    recommended_action=str(i.get("recommended_action") or ""),
                    status=str(i.get("status") or "OPEN"),
                )
                for i in issue_rows
            ],
            cross_document_checks=[
                CrossDocumentCheck.model_validate(c) for c in (row.get("cross_document_checks") or [])
            ],
            human_review_items=[HumanReviewItem.model_validate(r) for r in review_rows],
            llm_reasoning=LLMReasoningReport.model_validate(llm_raw) if llm_raw else None,
            handoff_payload=FinancialAnalysisHandoff.model_validate(row.get("handoff_payload") or {}),
            external_verification_notice=str(
                row.get("external_verification_notice") or DEFAULT_EXTERNAL_NOTICE
            ),
            source_snapshot_hash=str(row.get("source_snapshot_hash") or ""),
            deterministic_lock_verified=bool(row.get("deterministic_lock_verified", True)),
            llm_provider=row.get("llm_provider"),
            llm_model=row.get("llm_model"),
            llm_fallback_used=bool(row.get("llm_fallback_used", False)),
            llm_fallback_reason=row.get("llm_fallback_reason"),
            duration_ms=int(row.get("duration_ms") or 0),
            created_at=row.get("created_at") or datetime.now(UTC),
        )

    async def _fetch_with_children(self, row: dict[str, Any]) -> VerificationResult:
        vid = row["verification_id"]
        issues, reviews = await asyncio.gather(
            self._db.select("document_verification_issues", {"verification_id": f"eq.{vid}"}),
            self._db.select("document_human_review_queue", {"verification_id": f"eq.{vid}"}),
        )
        return self._hydrate(row, issues, reviews)

    async def get_by_idempotency_key(self, key: str) -> VerificationResult | None:
        rows = await self._db.select(
            "document_verification_runs", {"idempotency_key": f"eq.{key}", "limit": 1}
        )
        return await self._fetch_with_children(rows[0]) if rows else None

    async def get_latest_result(self, application_id: str) -> VerificationResult | None:
        rows = await self._db.select(
            "document_verification_runs",
            {"application_id": f"eq.{application_id}", "order": "created_at.desc", "limit": 1},
        )
        return await self._fetch_with_children(rows[0]) if rows else None

    async def list_results(self, application_id: str, *, limit: int = 20) -> list[VerificationResult]:
        rows = await self._db.select(
            "document_verification_runs",
            {"application_id": f"eq.{application_id}", "order": "created_at.desc", "limit": limit},
        )
        return [await self._fetch_with_children(r) for r in rows]

    async def save_verification_result(self, result: VerificationResult) -> None:
        await self._db.insert(
            "document_verification_runs",
            {
                "verification_id": result.verification_id,
                "application_id": result.application_id,
                "borrower_id": result.borrower_id,
                "idempotency_key": result.idempotency_key,
                "ruleset_version": result.ruleset_version,
                "decision": result.decision.value,
                "financial_analysis_ready": result.financial_analysis_ready,
                "readiness_reason": result.readiness_reason,
                "overall_confidence": result.overall_confidence,
                "total_documents": result.total_documents,
                "valid_documents": result.valid_documents,
                "issue_counts": result.issue_counts,
                "document_summaries": [s.model_dump(mode="json") for s in result.document_summaries],
                "completeness_summary": result.completeness_summary.model_dump(mode="json"),
                "cross_document_checks": [c.model_dump(mode="json") for c in result.cross_document_checks],
                "llm_reasoning_summary": (
                    result.llm_reasoning.model_dump(mode="json") if result.llm_reasoning else {}
                ),
                "handoff_payload": result.handoff_payload.model_dump(mode="json"),
                "external_verification_notice": result.external_verification_notice,
                "source_snapshot_hash": result.source_snapshot_hash,
                "deterministic_lock_verified": result.deterministic_lock_verified,
                "llm_provider": result.llm_provider,
                "llm_model": result.llm_model,
                "llm_fallback_used": result.llm_fallback_used,
                "llm_fallback_reason": result.llm_fallback_reason,
                "duration_ms": result.duration_ms,
            },
            ignore_duplicates=True,
        )
        if result.issues:
            await self._db.insert(
                "document_verification_issues",
                [
                    {
                        "issue_id": f"{result.verification_id}_{i.issue_id}",
                        "verification_id": result.verification_id,
                        "application_id": result.application_id,
                        "rule_id": i.rule_id,
                        "category": i.category,
                        "severity": i.severity.value,
                        "document_id": i.document_id,
                        "related_document_ids": i.related_document_ids,
                        "field_name": i.field_name,
                        "expected_value": i.expected_value,
                        "observed_value": i.observed_value,
                        "message": i.message,
                        "is_deterministic": i.is_deterministic,
                        "requires_human_review": i.requires_human_review,
                        "llm_analysis": i.llm_analysis,
                        "recommended_action": i.recommended_action,
                        "status": i.status,
                    }
                    for i in result.issues
                ],
                ignore_duplicates=True,
            )
        if result.human_review_items:
            await self._db.insert(
                "document_human_review_queue",
                [
                    {
                        "review_id": r.review_id,
                        "verification_id": result.verification_id,
                        "application_id": r.application_id,
                        "document_id": r.document_id,
                        "field_name": r.field_name,
                        "extracted_value": r.extracted_value,
                        "ocr_confidence": r.ocr_confidence,
                        "reason": r.reason,
                        "severity": r.severity.value,
                        "suggested_action": r.suggested_action,
                        "review_status": r.review_status,
                    }
                    for r in result.human_review_items
                ],
                ignore_duplicates=True,
            )

    async def list_review_queue(
        self, *, application_id: str | None = None, status: str = "PENDING_REVIEW", limit: int = 100
    ) -> list[HumanReviewItem]:
        params: dict[str, Any] = {"order": "created_at.asc", "limit": limit}
        if application_id:
            params["application_id"] = f"eq.{application_id}"
        if status and status != "ALL":
            params["review_status"] = f"eq.{status}"
        return [
            HumanReviewItem.model_validate(r)
            for r in await self._db.select("document_human_review_queue", params)
        ]

    async def resolve_review_item(
        self, review_id: str, resolution: ReviewResolutionRequest
    ) -> HumanReviewItem:
        rows = await self._db.patch(
            "document_human_review_queue",
            params={"review_id": f"eq.{review_id}"},
            payload={
                "review_status": resolution.review_status,
                "reviewer_id": resolution.reviewer_id,
                "reviewer_notes": resolution.reviewer_notes,
                "resolved_value": resolution.resolved_value,
                "reviewed_at": datetime.now(UTC).isoformat(),
            },
        )
        if not rows:
            raise ReviewItemNotFoundError(f"Review item '{review_id}' not found.")
        return HumanReviewItem.model_validate(rows[0])

    async def append_audit_event(self, event: AuditEvent) -> None:
        await self._db.insert("document_verification_audit_logs", event.model_dump(mode="json"))

    async def get_latest_audit_hash(self, application_id: str) -> str | None:
        rows = await self._db.select(
            "document_verification_audit_logs",
            {
                "application_id": f"eq.{application_id}",
                "select": "event_hash",
                "order": "event_ts.desc",
                "limit": 1,
            },
            optional=True,
        )
        return str(rows[0]["event_hash"]) if rows else None

    async def list_audit_events(self, application_id: str) -> list[AuditEvent]:
        rows = await self._db.select(
            "document_verification_audit_logs",
            {"application_id": f"eq.{application_id}", "order": "event_ts.asc"},
        )
        return [AuditEvent.model_validate(r) for r in rows]


class InMemoryDocVerifyStore:
    """Simple in-memory store for tests and local dry runs."""

    def __init__(self, applications: dict[str, ApplicationContext] | None = None) -> None:
        self._apps = {k: v.model_copy(deep=True) for k, v in (applications or {}).items()}
        self._by_id: dict[str, VerificationResult] = {}
        self._by_key: dict[str, str] = {}
        self._by_app: dict[str, list[str]] = {}
        self._reviews: dict[str, HumanReviewItem] = {}
        self._audits: dict[str, list[AuditEvent]] = {}

    async def get_application_context(self, application_id: str) -> ApplicationContext:
        ctx = self._apps.get(application_id)
        if ctx is None:
            raise ApplicationNotFoundError(f"Application '{application_id}' not found.")
        return ctx.model_copy(deep=True)

    async def get_by_idempotency_key(self, key: str) -> VerificationResult | None:
        vid = self._by_key.get(key)
        return self._by_id[vid].model_copy(deep=True) if vid and vid in self._by_id else None

    async def get_latest_result(self, application_id: str) -> VerificationResult | None:
        ids = self._by_app.get(application_id) or []
        return self._by_id[ids[-1]].model_copy(deep=True) if ids else None

    async def list_results(self, application_id: str, *, limit: int = 20) -> list[VerificationResult]:
        ids = list(reversed(self._by_app.get(application_id) or []))[:limit]
        return [self._by_id[i].model_copy(deep=True) for i in ids]

    async def save_verification_result(self, result: VerificationResult) -> None:
        copy = result.model_copy(deep=True)
        self._by_id[copy.verification_id] = copy
        self._by_key[copy.idempotency_key] = copy.verification_id
        self._by_app.setdefault(copy.application_id, []).append(copy.verification_id)
        for item in copy.human_review_items:
            self._reviews[item.review_id] = item.model_copy(deep=True)

    async def list_review_queue(
        self, *, application_id: str | None = None, status: str = "PENDING_REVIEW", limit: int = 100
    ) -> list[HumanReviewItem]:
        items = list(self._reviews.values())
        if application_id:
            items = [i for i in items if i.application_id == application_id]
        if status and status != "ALL":
            items = [i for i in items if i.review_status == status]
        return [i.model_copy(deep=True) for i in items[:limit]]

    async def resolve_review_item(
        self, review_id: str, resolution: ReviewResolutionRequest
    ) -> HumanReviewItem:
        item = self._reviews.get(review_id)
        if item is None:
            raise ReviewItemNotFoundError(f"Review item '{review_id}' not found.")
        updated = item.model_copy(
            update={
                "review_status": resolution.review_status,
                "reviewer_id": resolution.reviewer_id,
                "reviewer_notes": resolution.reviewer_notes,
                "resolved_value": resolution.resolved_value,
                "reviewed_at": datetime.now(UTC),
            }
        )
        self._reviews[review_id] = updated
        return updated.model_copy(deep=True)

    async def append_audit_event(self, event: AuditEvent) -> None:
        self._audits.setdefault(event.application_id, []).append(event.model_copy(deep=True))

    async def get_latest_audit_hash(self, application_id: str) -> str | None:
        events = self._audits.get(application_id) or []
        return events[-1].event_hash if events else None

    async def list_audit_events(self, application_id: str) -> list[AuditEvent]:
        return [e.model_copy(deep=True) for e in (self._audits.get(application_id) or [])]
