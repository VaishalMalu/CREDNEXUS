"""Litestar middlewares & dependencies for DB sessions, authentication, and RBAC."""

from __future__ import annotations

from collections.abc import AsyncIterator

from litestar import Request
from sqlalchemy.ext.asyncio import AsyncSession

from crednexus.infrastructure.database.session import get_session_factory
from crednexus.shared.exceptions import AuthenticationError
from crednexus.shared.security.jwt_auth import AuthenticatedUser, decode_access_token


async def provide_db_session() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_current_user(request: Request) -> AuthenticatedUser:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise AuthenticationError("Missing Bearer authorization token.")
    token = auth_header.removeprefix("Bearer ").strip()
    return decode_access_token(token)
