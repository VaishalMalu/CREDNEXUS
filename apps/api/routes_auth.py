"""Authentication, Registration, and User Profile Routes (/api/v1/auth)."""

from __future__ import annotations

import uuid

from litestar import Controller, Request, get, post, put
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.models import RoleORM, UserORM
from crednexus.shared.exceptions import AuthenticationError, ConflictError
from crednexus.shared.security.jwt_auth import AuthenticatedUser, create_access_token
from crednexus.shared.security.password import hash_password, verify_password

from .dependencies import get_current_user


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    preferred_language: str = Field(default="en", pattern="^(en|ta|hi)$")


class LanguageUpdateRequest(BaseModel):
    preferred_language: str = Field(pattern="^(en|ta|hi)$")


class AuthController(Controller):
    path = "/api/v1/auth"

    @post("/login")
    async def login(self, data: LoginRequest, db_session: AsyncSession) -> dict:
        stmt = (
            select(UserORM, RoleORM)
            .join(RoleORM, UserORM.role_id == RoleORM.role_id)
            .where(UserORM.email == data.email.lower())
        )
        row = (await db_session.execute(stmt)).first()
        if not row:
            raise AuthenticationError("Invalid email or password.")
        user, role = row
        if not user.is_active:
            raise AuthenticationError("User account is disabled.")
        if not verify_password(data.password, user.password_hash):
            raise AuthenticationError("Invalid email or password.")

        auth_user = AuthenticatedUser(
            user_id=user.user_id,
            email=user.email,
            role_name=role.role_name,
            full_name=user.full_name,
            preferred_language=user.preferred_language,
        )
        token = create_access_token(auth_user)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "user_id": user.user_id,
                "email": user.email,
                "full_name": user.full_name,
                "role": role.role_name,
                "preferred_language": user.preferred_language,
            },
        }

    @post("/register")
    async def register(self, data: RegisterRequest, db_session: AsyncSession) -> dict:
        existing = (
            await db_session.execute(select(UserORM).where(UserORM.email == data.email.lower()))
        ).scalar_one_or_none()
        if existing:
            raise ConflictError("An account with this email already exists.")

        user = UserORM(
            user_id=f"USR_{uuid.uuid4().hex[:10].upper()}",
            email=data.email.lower(),
            full_name=data.full_name.strip(),
            password_hash=hash_password(data.password),
            role_id="ROLE_BORROWER",
            preferred_language=data.preferred_language,
            is_active=True,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.flush()

        auth_user = AuthenticatedUser(
            user_id=user.user_id,
            email=user.email,
            role_name="borrower",
            full_name=user.full_name,
            preferred_language=user.preferred_language,
        )
        return {
            "access_token": create_access_token(auth_user),
            "token_type": "bearer",
            "user": {
                "user_id": user.user_id,
                "email": user.email,
                "full_name": user.full_name,
                "role": "borrower",
                "preferred_language": user.preferred_language,
            },
        }

    @get("/me")
    async def me(self, request: Request) -> dict:
        user = get_current_user(request)
        return {
            "user_id": user.user_id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role_name,
            "preferred_language": user.preferred_language,
        }

    @put("/language")
    async def update_language(
        self, request: Request, data: LanguageUpdateRequest, db_session: AsyncSession
    ) -> dict:
        auth_user = get_current_user(request)
        user = (
            await db_session.execute(select(UserORM).where(UserORM.user_id == auth_user.user_id))
        ).scalar_one_or_none()
        if user:
            user.preferred_language = data.preferred_language
        return {"preferred_language": data.preferred_language}
