"""Borrower, Loan Application, and Document Intake Routes."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

from litestar import Controller, Request, get, post
from litestar.datastructures import UploadFile
from litestar.enums import RequestEncodingType
from litestar.params import Body
from litestar.response import File
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    BorrowerORM,
    DocumentORM,
    KycRecordORM,
    LoanApplicationORM,
    LoanProductORM,
    UdyamRecordORM,
)
from crednexus.infrastructure.file_storage.local_storage import store_uploaded_bytes
from crednexus.modules.approval_audit.application.services.audit_service import append_audit_event
from crednexus.modules.document_intelligence.application.services.pdf_extractor import (
    extract_document_content,
)
from crednexus.shared.exceptions import AuthorizationError, NotFoundError
from crednexus.shared.security.rbac import UserRole, require_roles

from ..middlewares.auth import get_current_user
from ..schemas.cases import CreateApplicationRequest


class ApplicationsController(Controller):
    path = "/api/v1/applications"

    @get("/products")
    async def list_products(self, db_session: AsyncSession) -> list[dict]:
        rows = (await db_session.execute(select(LoanProductORM).where(LoanProductORM.is_active.is_(True)))).scalars().all()
        return [
            {
                "product_code": r.product_code,
                "product_name": r.product_name,
                "description": r.description,
                "min_amount_inr": float(r.min_amount_inr),
                "max_amount_inr": float(r.max_amount_inr),
                "min_tenure_months": r.min_tenure_months,
                "max_tenure_months": r.max_tenure_months,
                "base_interest_rate_pct": float(r.base_interest_rate_pct),
                "collateral_free_limit_inr": float(r.collateral_free_limit_inr),
            }
            for r in rows
        ]

    @get("/")
    async def list_applications(
        self,
        request: Request,
        db_session: AsyncSession,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
        search: str | None = None,
    ) -> dict:
        user = get_current_user(request)
        stmt = (
            select(LoanApplicationORM, BorrowerORM)
            .join(BorrowerORM, LoanApplicationORM.borrower_id == BorrowerORM.borrower_id)
        )
        if user.role_name == UserRole.BORROWER:
            stmt = stmt.where(BorrowerORM.user_id == user.user_id)
        if status:
            stmt = stmt.where(LoanApplicationORM.status == status)
        if search:
            like = f"%{search}%"
            stmt = stmt.where(
                (BorrowerORM.business_name.ilike(like))
                | (LoanApplicationORM.case_id.ilike(like))
                | (BorrowerORM.borrower_id.ilike(like))
            )

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db_session.execute(count_stmt)).scalar() or 0

        stmt = stmt.order_by(desc(LoanApplicationORM.created_at)).offset((page - 1) * page_size).limit(page_size)
        rows = (await db_session.execute(stmt)).all()
        items = [
            {
                "case_id": app.case_id,
                "borrower_id": app.borrower_id,
                "business_name": b.business_name,
                "sector": b.sector,
                "state": b.state,
                "vintage_years": float(b.vintage_years or 0),
                "requested_amount_inr": float(app.requested_amount_inr),
                "requested_tenure_months": app.requested_tenure_months,
                "status": app.status,
                "current_stage": app.current_stage,
                "rework_loop_count": app.rework_loop_count,
                "application_date": str(app.application_date),
                "is_synthetic_demo": app.is_synthetic_demo,
            }
            for app, b in rows
        ]
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    @post("/")
    async def create_application(
        self, request: Request, data: CreateApplicationRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.BORROWER, UserRole.CREDIT_OFFICER, UserRole.ADMIN)

        borrower_id = f"MSME_{uuid.uuid4().hex[:8].upper()}"
        case_id = f"CASE_{uuid.uuid4().hex[:8].upper()}"
        form_section_02 = data.application_details.get("section_02", {})

        borrower = BorrowerORM(
            borrower_id=borrower_id,
            user_id=user.user_id if user.role_name == UserRole.BORROWER else None,
            business_name=data.business_name.strip(),
            constitution=data.constitution,
            owner_name=data.owner_name.strip(),
            sector=data.sector,
            state=data.state,
            district=data.district,
            pin_code=form_section_02.get("registeredPin") or None,
            business_address=form_section_02.get("registeredAddress") or None,
            contact_email=form_section_02.get("registeredEmail") or None,
            contact_phone=form_section_02.get("registeredMobile") or None,
            vintage_years=Decimal(str(data.vintage_years)),
            annual_turnover_ttm_inr=(
                Decimal(str(data.annual_turnover_ttm_inr))
                if data.annual_turnover_ttm_inr is not None
                else None
            ),
            application_date=date.today(),
            loan_product=data.product_code,
            loan_purpose=data.loan_purpose,
            requested_amount_inr=Decimal(str(data.requested_amount_inr)),
            requested_tenure_months=data.requested_tenure_months,
            data_origin="portal_submission",
        )
        db_session.add(borrower)
        await db_session.flush()

        app = LoanApplicationORM(
            case_id=case_id,
            borrower_id=borrower_id,
            product_code=data.product_code,
            application_date=date.today(),
            requested_amount_inr=Decimal(str(data.requested_amount_inr)),
            requested_tenure_months=data.requested_tenure_months,
            loan_purpose=data.loan_purpose,
            application_details=data.application_details,
            status="SUBMITTED" if data.submit_immediately else "DRAFT",
            current_stage="DOCUMENT_INTAKE",
            is_synthetic_demo=False,
        )
        db_session.add(app)

        if data.udyam_number and data.udyam_number.strip():
            db_session.add(
                UdyamRecordORM(
                    udyam_number=data.udyam_number.strip().upper(),
                    borrower_id=borrower_id,
                    enterprise_name=data.business_name.strip(),
                    category_declared=(
                        data.application_details.get("section_14", {}).get("msmeClassification")
                        or "Pending Verification"
                    ),
                    turnover_declared_inr=(
                        Decimal(str(data.annual_turnover_ttm_inr))
                        if data.annual_turnover_ttm_inr is not None
                        else None
                    ),
                    registration_status="Pending Verification",
                )
            )
        if data.pan_number and data.pan_number.strip():
            raw_pan = data.pan_number.strip().upper()
            masked_pan = f"{raw_pan[:2]}****{raw_pan[-2:]}" if len(raw_pan) >= 4 else "XXXXXX"
            db_session.add(
                KycRecordORM(
                    borrower_id=borrower_id,
                    pan_masked=masked_pan,
                    kyc_mode="PORTAL_INTAKE",
                    sanctions_screen_result="Clear",
                    kyc_overall_status="Pending",
                    kyc_date=date.today(),
                )
            )

        await append_audit_event(
            db_session,
            case_id=case_id,
            borrower_id=borrower_id,
            actor_type=user.role_name.upper(),
            actor_id=user.user_id,
            action="APPLICATION_CREATED",
            entity_ref=case_id,
            payload={
                "status": app.status,
                "requested_amount_inr": data.requested_amount_inr,
                "gstin_provided": bool(data.gstin),
                "udyam_provided": bool(data.udyam_number),
            },
        )
        return {"case_id": case_id, "borrower_id": borrower_id, "status": app.status}


class DocumentsController(Controller):
    path = "/api/v1/documents"

    @post("/extract-preview")
    async def extract_preview(
        self,
        request: Request,
        doc_type: str,
        data: UploadFile = Body(media_type=RequestEncodingType.MULTI_PART),
    ) -> dict[str, Any]:
        """Run real PaddleOCR-VL-1.6 extraction on a document before case submission."""
        get_current_user(request)
        raw_bytes = await data.read()
        storage_uri, sha256, size_bytes = store_uploaded_bytes(
            case_id="PREVIEW",
            file_name=data.filename or "document.pdf",
            content_type=data.content_type or "application/octet-stream",
            data=raw_bytes,
        )
        extraction = extract_document_content(
            file_path=storage_uri,
            doc_type=doc_type,
            document_id=f"PREVIEW_{sha256[:8].upper()}",
            file_checksum=sha256,
        )
        return {
            "file_name": data.filename,
            "file_size_bytes": size_bytes,
            "sha256": sha256,
            "extraction": extraction,
        }

    @post("/upload")
    async def upload_document(
        self,
        request: Request,
        db_session: AsyncSession,
        case_id: str,
        doc_type: str,
        data: UploadFile = Body(media_type=RequestEncodingType.MULTI_PART),
        linked_gap_id: str | None = None,
    ) -> dict:
        user = get_current_user(request)
        app = (
            await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
        ).scalar_one_or_none()
        if not app:
            raise NotFoundError(f"Case '{case_id}' not found.")

        borrower = (
            await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == app.borrower_id))
        ).scalar_one()
        if user.role_name == UserRole.BORROWER and borrower.user_id != user.user_id:
            raise AuthorizationError("Cannot upload documents to another borrower's case.")

        raw_bytes = await data.read()
        storage_uri, sha256, size_bytes = store_uploaded_bytes(
            case_id=case_id,
            file_name=data.filename,
            content_type=data.content_type or "application/pdf",
            data=raw_bytes,
        )

        dup = (
            await db_session.execute(
                select(DocumentORM).where(DocumentORM.case_id == case_id, DocumentORM.sha256 == sha256)
            )
        ).scalar_one_or_none()

        doc_id = f"DOC_{uuid.uuid4().hex[:10].upper()}"
        doc = DocumentORM(
            document_id=doc_id,
            case_id=case_id,
            borrower_id=app.borrower_id,
            doc_type=doc_type,
            file_name=data.filename,
            mime_type=data.content_type,
            file_size_bytes=size_bytes,
            storage_uri=storage_uri,
            processing_status="QUEUED",
            ocr_confidence=Decimal("0.0"),
            sha256=sha256,
            is_duplicate=dup is not None,
            linked_gap_id=linked_gap_id,
            rework_loop=app.rework_loop_count,
        )
        db_session.add(doc)

        await append_audit_event(
            db_session,
            case_id=case_id,
            borrower_id=app.borrower_id,
            actor_type=user.role_name.upper(),
            actor_id=user.user_id,
            action="DOCUMENT_UPLOADED",
            entity_ref=doc_id,
            payload={"doc_type": doc_type, "sha256": sha256, "is_duplicate": dup is not None},
        )

        import asyncio
        from crednexus.infrastructure.database.session import get_session_factory

        async def _run_ocr_background() -> None:
            extraction = await asyncio.to_thread(
                extract_document_content,
                file_path=storage_uri,
                doc_type=doc_type,
                document_id=doc_id,
                file_checksum=sha256,
            )
            async with get_session_factory()() as bg_session:
                bg_doc = (
                    await bg_session.execute(select(DocumentORM).where(DocumentORM.document_id == doc_id))
                ).scalar_one_or_none()
                if bg_doc:
                    bg_doc.processing_status = extraction.get("processing_status", "EXTRACTED")
                    bg_doc.ocr_confidence = Decimal(str(extraction.get("ocr_confidence") or 0.0))
                    await bg_session.commit()

        asyncio.create_task(_run_ocr_background())

        return {
            "document_id": doc_id,
            "case_id": case_id,
            "doc_type": doc_type,
            "processing_status": doc.processing_status,
            "is_duplicate": doc.is_duplicate,
        }

    @get("/{document_id:str}/file")
    async def get_document_file(
        self,
        request: Request,
        document_id: str,
        db_session: AsyncSession,
    ) -> File:
        user = get_current_user(request)
        doc = (
            await db_session.execute(select(DocumentORM).where(DocumentORM.document_id == document_id))
        ).scalar_one_or_none()
        if not doc:
            raise NotFoundError(f"Document '{document_id}' not found.")

        borrower = (
            await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == doc.borrower_id))
        ).scalar_one()
        if user.role_name == UserRole.BORROWER and borrower.user_id != user.user_id:
            raise AuthorizationError("Cannot view documents belonging to another borrower.")

        file_path = Path(doc.storage_uri)
        if not file_path.exists():
            raise NotFoundError(f"Stored file for document '{document_id}' is missing on disk.")

        return File(
            path=file_path,
            filename=doc.file_name,
            media_type=doc.mime_type or "application/octet-stream",
            content_disposition_type="inline",
        )

    @get("/{document_id:str}/status")
    async def get_document_status(
        self,
        request: Request,
        document_id: str,
        db_session: AsyncSession,
    ) -> dict[str, Any]:
        user = get_current_user(request)
        doc = (
            await db_session.execute(select(DocumentORM).where(DocumentORM.document_id == document_id))
        ).scalar_one_or_none()
        if not doc:
            raise NotFoundError(f"Document '{document_id}' not found.")
        borrower = (
            await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == doc.borrower_id))
        ).scalar_one()
        if user.role_name == UserRole.BORROWER and borrower.user_id != user.user_id:
            raise AuthorizationError("Cannot view documents belonging to another borrower.")
        return {
            "document_id": doc.document_id,
            "case_id": doc.case_id,
            "doc_type": doc.doc_type,
            "processing_status": doc.processing_status,
            "ocr_confidence": float(doc.ocr_confidence or 0.0),
            "is_duplicate": doc.is_duplicate,
        }

    @get("/{document_id:str}/extraction")
    async def get_document_extraction(
        self,
        request: Request,
        document_id: str,
        db_session: AsyncSession,
    ) -> dict[str, Any]:
        user = get_current_user(request)
        doc = (
            await db_session.execute(select(DocumentORM).where(DocumentORM.document_id == document_id))
        ).scalar_one_or_none()
        if not doc:
            raise NotFoundError(f"Document '{document_id}' not found.")
        borrower = (
            await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == doc.borrower_id))
        ).scalar_one()
        if user.role_name == UserRole.BORROWER and borrower.user_id != user.user_id:
            raise AuthorizationError("Cannot view documents belonging to another borrower.")
        file_path = Path(doc.storage_uri)
        if not file_path.exists():
            raise NotFoundError(f"Stored file for document '{document_id}' is missing on disk.")
        extraction = extract_document_content(
            file_path=file_path,
            doc_type=doc.doc_type,
            document_id=doc.document_id,
            file_checksum=doc.sha256,
        )
        return {"document_id": doc.document_id, "case_id": doc.case_id, "extraction": extraction}

    @get("/{document_id:str}/evidence")
    async def get_document_evidence(
        self,
        request: Request,
        document_id: str,
        db_session: AsyncSession,
    ) -> dict[str, Any]:
        res = await self.get_document_extraction(request, document_id, db_session)
        extraction = res["extraction"]
        return {
            "document_id": document_id,
            "pages": extraction.get("pages", []),
            "field_evidence": extraction.get("field_evidence", []),
            "validation_results": extraction.get("validation_results", []),
        }

    @post("/{document_id:str}/reprocess")
    async def reprocess_document(
        self,
        request: Request,
        document_id: str,
        db_session: AsyncSession,
    ) -> dict[str, Any]:
        user = get_current_user(request)
        doc = (
            await db_session.execute(select(DocumentORM).where(DocumentORM.document_id == document_id))
        ).scalar_one_or_none()
        if not doc:
            raise NotFoundError(f"Document '{document_id}' not found.")
        borrower = (
            await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == doc.borrower_id))
        ).scalar_one()
        if user.role_name == UserRole.BORROWER and borrower.user_id != user.user_id:
            raise AuthorizationError("Cannot reprocess documents belonging to another borrower.")
        file_path = Path(doc.storage_uri)
        if not file_path.exists():
            raise NotFoundError(f"Stored file for document '{document_id}' is missing on disk.")
        extraction = extract_document_content(
            file_path=file_path,
            doc_type=doc.doc_type,
            document_id=doc.document_id,
            file_checksum=doc.sha256,
        )
        doc.processing_status = extraction.get("processing_status", doc.processing_status)
        doc.ocr_confidence = Decimal(str(extraction.get("ocr_confidence") or 0.0))
        await append_audit_event(
            db_session,
            case_id=doc.case_id,
            borrower_id=doc.borrower_id,
            actor_type=user.role_name.upper(),
            actor_id=user.user_id,
            action="DOCUMENT_REPROCESSED",
            entity_ref=doc.document_id,
            payload={"processing_status": doc.processing_status, "ocr_engine": extraction.get("ocr_engine")},
        )
        return {
            "document_id": doc.document_id,
            "processing_status": doc.processing_status,
            "extraction": extraction,
        }

    @get("/case/{case_id:str}")
    async def list_case_documents(
        self,
        request: Request,
        case_id: str,
        db_session: AsyncSession,
    ) -> list[dict[str, Any]]:
        user = get_current_user(request)
        app = (
            await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == case_id))
        ).scalar_one_or_none()
        if not app:
            raise NotFoundError(f"Case '{case_id}' not found.")
        borrower = (
            await db_session.execute(select(BorrowerORM).where(BorrowerORM.borrower_id == app.borrower_id))
        ).scalar_one()
        if user.role_name == UserRole.BORROWER and borrower.user_id != user.user_id:
            raise AuthorizationError("Cannot list documents belonging to another borrower.")
        docs = (
            await db_session.execute(select(DocumentORM).where(DocumentORM.case_id == case_id))
        ).scalars().all()
        return [
            {
                "document_id": d.document_id,
                "case_id": d.case_id,
                "doc_type": d.doc_type,
                "file_name": d.file_name,
                "processing_status": d.processing_status,
                "ocr_confidence": float(d.ocr_confidence or 0.0),
                "is_duplicate": d.is_duplicate,
                "sha256": d.sha256,
            }
            for d in docs
        ]
