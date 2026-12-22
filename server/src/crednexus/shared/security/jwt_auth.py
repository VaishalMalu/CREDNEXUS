"""JWT token issuance and validation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from crednexus.shared.config import get_settings
from crednexus.shared.exceptions import AuthenticationError


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    email: str
    role_name: str
    full_name: str
    preferred_language: str = "en"


def create_access_token(user: AuthenticatedUser) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": user.user_id,
        "email": user.email,
        "role": user.role_name,
        "name": user.full_name,
        "lang": user.preferred_language,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> AuthenticatedUser:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return AuthenticatedUser(
            user_id=str(payload["sub"]),
            email=str(payload["email"]),
            role_name=str(payload["role"]),
            full_name=str(payload.get("name", "")),
            preferred_language=str(payload.get("lang", "en")),
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token.") from exc
