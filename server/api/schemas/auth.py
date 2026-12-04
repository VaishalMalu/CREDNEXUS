"""Authentication & User Profile Validators."""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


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
