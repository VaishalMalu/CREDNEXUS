"""Voice Verification, Video Verification, Policies, and Admin Monitoring Routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from litestar import Controller, Request, get, post, put
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import (
    AgentExecutionLogORM,
    AuditTrailORM,
    EvidenceGapORM,
    LendingPolicyORM,
    LoanApplicationORM,
    UserORM,
    VerificationSessionORM,
    VideoSessionORM,
    VoiceInteractionORM,
)
from crednexus.infrastructure.llm.provider import LLMProviderRouter
from crednexus.modules.approval_audit.application.services.audit_service import append_audit_event
from crednexus.modules.video_verification.application.services.video_service import get_default_checklist
from crednexus.modules.voice_verification.application.services.voice_service import (
    generate_voice_assistant_reply,
)
from crednexus.shared.exceptions import NotFoundError
from crednexus.shared.security.rbac import UserRole, require_roles

from .dependencies import get_current_user


class VoiceTurnRequest(BaseModel):
    case_id: str
    language: str = Field(default="en", pattern="^(en|ta|hi)$")
    consent_captured: bool = True
    message: str = Field(min_length=1, max_length=1000)


class VideoCreateRequest(BaseModel):
    case_id: str
    consent_captured: bool = True
    language: str = Field(default="en", pattern="^(en|ta|hi)$")


class VideoReviewRequest(BaseModel):
    review_status: str = Field(pattern="^(VERIFIED_BY_OFFICER|FLAGGED_FOR_FOLLOWUP|REJECTED)$")
    notes: str = Field(min_length=3)


class PolicyUpdateRequest(BaseModel):
    threshold: str
    is_active: bool = True


class VoiceController(Controller):
    path = "/api/v1/voice"

    @post("/interact")
    async def voice_interact(
        self, request: Request, data: VoiceTurnRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        app = (
            await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == data.case_id))
        ).scalar_one_or_none()
        if not app:
            raise NotFoundError(f"Case '{data.case_id}' not found.")

        gaps = (
            await db_session.execute(
                select(EvidenceGapORM).where(
                    EvidenceGapORM.case_id == data.case_id, EvidenceGapORM.status.in_(["OPEN", "REQUESTED"])
                )
            )
        ).scalars().all()
        gap_descs = [g.required_evidence for g in gaps]

        reply = generate_voice_assistant_reply(
            language=data.language,
            borrower_message=data.message,
            pending_gaps=gap_descs,
            application_status=app.status,
        )

        sess_id = f"VS_{uuid.uuid4().hex[:10].upper()}"
        sess = VerificationSessionORM(
            session_id=sess_id,
            case_id=data.case_id,
            borrower_id=app.borrower_id,
            channel="VOICE",
            language=data.language,
            consent_captured=data.consent_captured,
            consent_timestamp=datetime.now(UTC) if data.consent_captured else None,
            status="COMPLETED",
            completed_at=datetime.now(UTC),
        )
        db_session.add(sess)
        await db_session.flush()

        db_session.add(
            VoiceInteractionORM(
                interaction_id=f"VINT_{uuid.uuid4().hex[:10].upper()}",
                session_id=sess_id,
                case_id=data.case_id,
                borrower_id=app.borrower_id,
                language=data.language,
                speaker="BORROWER",
                transcript_text=data.message,
                stt_provider=reply["stt_provider"],
                tts_provider=reply["tts_provider"],
                escalated_to_human=reply["escalated_to_human"],
            )
        )
        db_session.add(
            VoiceInteractionORM(
                interaction_id=f"VINT_{uuid.uuid4().hex[:10].upper()}",
                session_id=sess_id,
                case_id=data.case_id,
                borrower_id=app.borrower_id,
                language=data.language,
                speaker="VOICE_AGENT",
                transcript_text=reply["reply_text"],
                stt_provider=reply["stt_provider"],
                tts_provider=reply["tts_provider"],
                escalated_to_human=reply["escalated_to_human"],
            )
        )
        await append_audit_event(
            db_session,
            case_id=data.case_id,
            borrower_id=app.borrower_id,
            actor_type=user.role_name.upper(),
            actor_id=user.user_id,
            action="VOICE_VERIFICATION_INTERACTION",
            entity_ref=sess_id,
            payload={"language": data.language, "escalated": reply["escalated_to_human"]},
        )
        return {"session_id": sess_id, **reply}


class VideoController(Controller):
    path = "/api/v1/video"

    @post("/sessions")
    async def create_video_session(
        self, request: Request, data: VideoCreateRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        app = (
            await db_session.execute(select(LoanApplicationORM).where(LoanApplicationORM.case_id == data.case_id))
        ).scalar_one_or_none()
        if not app:
            raise NotFoundError(f"Case '{data.case_id}' not found.")

        sess_id = f"VS_{uuid.uuid4().hex[:10].upper()}"
        vid_id = f"VID_{uuid.uuid4().hex[:10].upper()}"
        sess = VerificationSessionORM(
            session_id=sess_id,
            case_id=data.case_id,
            borrower_id=app.borrower_id,
            channel="VIDEO",
            language=data.language,
            consent_captured=data.consent_captured,
            consent_timestamp=datetime.now(UTC) if data.consent_captured else None,
            status="PENDING_HUMAN_REVIEW",
        )
        db_session.add(sess)
        await db_session.flush()

        checklist = get_default_checklist()
        if data.consent_captured:
            checklist[0]["checked"] = True
        vid = VideoSessionORM(
            video_session_id=vid_id,
            session_id=sess_id,
            case_id=data.case_id,
            borrower_id=app.borrower_id,
            checklist=checklist,
            review_status="PENDING_HUMAN_REVIEW",
        )
        db_session.add(vid)
        await append_audit_event(
            db_session,
            case_id=data.case_id,
            borrower_id=app.borrower_id,
            actor_type=user.role_name.upper(),
            actor_id=user.user_id,
            action="VIDEO_SESSION_CREATED",
            entity_ref=vid_id,
            payload={"consent_captured": data.consent_captured},
        )
        return {"session_id": sess_id, "video_session_id": vid_id, "checklist": checklist, "review_status": vid.review_status}

    @get("/sessions/{case_id:str}")
    async def list_case_video_sessions(self, request: Request, case_id: str, db_session: AsyncSession) -> list[dict]:
        get_current_user(request)
        rows = (
            await db_session.execute(select(VideoSessionORM).where(VideoSessionORM.case_id == case_id))
        ).scalars().all()
        return [
            {
                "video_session_id": r.video_session_id,
                "session_id": r.session_id,
                "case_id": r.case_id,
                "checklist": r.checklist,
                "review_status": r.review_status,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]

    @post("/sessions/{video_session_id:str}/review")
    async def review_video_session(
        self,
        request: Request,
        video_session_id: str,
        data: VideoReviewRequest,
        db_session: AsyncSession,
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.CREDIT_OFFICER, UserRole.ADMIN)
        vid = (
            await db_session.execute(
                select(VideoSessionORM).where(VideoSessionORM.video_session_id == video_session_id)
            )
        ).scalar_one_or_none()
        if not vid:
            raise NotFoundError("Video session not found.")
        vid.review_status = data.review_status
        sess = (
            await db_session.execute(
                select(VerificationSessionORM).where(VerificationSessionORM.session_id == vid.session_id)
            )
        ).scalar_one()
        sess.officer_reviewer_id = user.user_id
        sess.officer_review_notes = data.notes
        sess.status = data.review_status
        sess.completed_at = datetime.now(UTC)
        return {"video_session_id": video_session_id, "review_status": vid.review_status}


class AdminController(Controller):
    path = "/api/v1/admin"

    @get("/policies")
    async def list_policies(self, request: Request, db_session: AsyncSession) -> list[dict]:
        get_current_user(request)
        rows = (await db_session.execute(select(LendingPolicyORM).order_by(LendingPolicyORM.policy_id))).scalars().all()
        return [
            {
                "policy_id": p.policy_id,
                "category": p.category,
                "parameter": p.parameter,
                "operator": p.operator,
                "threshold": p.threshold,
                "unit": p.unit,
                "severity": p.severity,
                "action_on_breach": p.action_on_breach,
                "rule_text": p.rule_text,
                "source_type": p.source_type,
                "is_active": p.is_active,
            }
            for p in rows
        ]

    @put("/policies/{policy_id:str}")
    async def update_policy(
        self, request: Request, policy_id: str, data: PolicyUpdateRequest, db_session: AsyncSession
    ) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.ADMIN)
        pol = (
            await db_session.execute(select(LendingPolicyORM).where(LendingPolicyORM.policy_id == policy_id))
        ).scalar_one_or_none()
        if not pol:
            raise NotFoundError(f"Policy '{policy_id}' not found.")
        pol.threshold = data.threshold
        pol.is_active = data.is_active
        return {"policy_id": policy_id, "threshold": pol.threshold, "is_active": pol.is_active}

    @get("/monitoring")
    async def agent_monitoring(self, request: Request, db_session: AsyncSession) -> dict:
        user = get_current_user(request)
        require_roles(user, UserRole.ADMIN, UserRole.CREDIT_OFFICER)

        llm_health = await LLMProviderRouter().check_primary_health()
        total_runs = (await db_session.execute(select(func.count(AgentExecutionLogORM.run_id)))).scalar() or 0
        avg_ms = (await db_session.execute(select(func.avg(AgentExecutionLogORM.duration_ms)))).scalar() or 0
        total_tokens = (
            await db_session.execute(
                select(func.sum(AgentExecutionLogORM.tokens_in + AgentExecutionLogORM.tokens_out))
            )
        ).scalar() or 0
        recent_runs = (
            await db_session.execute(
                select(AgentExecutionLogORM).order_by(desc(AgentExecutionLogORM.started_at)).limit(25)
            )
        ).scalars().all()

        return {
            "llm_primary_health": llm_health,
            "total_agent_runs": int(total_runs),
            "avg_duration_ms": round(float(avg_ms), 2),
            "total_tokens": int(total_tokens),
            "recent_runs": [
                {
                    "run_id": r.run_id,
                    "case_id": r.case_id,
                    "agent": r.agent,
                    "status": r.status,
                    "duration_ms": r.duration_ms,
                    "model": r.model,
                    "fallback_level": r.fallback_level,
                    "tokens_in": r.tokens_in,
                    "tokens_out": r.tokens_out,
                }
                for r in recent_runs
            ],
        }

    @get("/audit-logs")
    async def list_audit_logs(self, request: Request, db_session: AsyncSession, limit: int = 50) -> list[dict]:
        user = get_current_user(request)
        require_roles(user, UserRole.ADMIN, UserRole.CREDIT_OFFICER)
        rows = (
            await db_session.execute(select(AuditTrailORM).order_by(desc(AuditTrailORM.event_ts)).limit(limit))
        ).scalars().all()
        return [
            {
                "event_id": a.event_id,
                "case_id": a.case_id,
                "actor_type": a.actor_type,
                "actor_id": a.actor_id,
                "action": a.action,
                "entity_ref": a.entity_ref,
                "event_hash": a.event_hash,
                "prev_event_hash": a.prev_event_hash,
                "event_ts": a.event_ts.isoformat() if a.event_ts else None,
            }
            for a in rows
        ]

    @get("/users")
    async def list_users(self, request: Request, db_session: AsyncSession) -> list[dict]:
        user = get_current_user(request)
        require_roles(user, UserRole.ADMIN)
        rows = (await db_session.execute(select(UserORM))).scalars().all()
        return [
            {
                "user_id": u.user_id,
                "email": u.email,
                "full_name": u.full_name,
                "role_id": u.role_id,
                "preferred_language": u.preferred_language,
                "is_active": u.is_active,
            }
            for u in rows
        ]
