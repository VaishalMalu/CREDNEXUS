"""Centralized application & multi-agent platform settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class PlatformSettings(BaseSettings):
    """Unified runtime settings for the multi-agent FastAPI platform & Supabase layer."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Platform metadata
    app_name: str = "CredNexus Multi-Agent Underwriting Platform"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = False
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )
    platform_api_key: str = Field(default="", alias="DOC_VERIFY_API_KEY")

    # Centralized Supabase connection
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_anon_key: str = ""
    supabase_timeout_seconds: float = 15.0
    supabase_max_retries: int = 2

    # Centralized LLM defaults (Agno model factory)
    llm_primary_provider: Literal[
        "deterministic_only", "ollama", "openai", "openai_compatible", "google"
    ] = Field(default="ollama", alias="DOC_VERIFY_LLM_PROVIDER")
    llm_primary_model: str = Field(default="gpt-oss:120b", alias="DOC_VERIFY_LLM_MODEL")
    ollama_base_url: str = Field(default="http://localhost:11434", alias="DOC_VERIFY_OLLAMA_BASE_URL")
    openai_api_key: str = Field(default="", alias="DOC_VERIFY_OPENAI_API_KEY")
    openai_base_url: str = Field(default="", alias="DOC_VERIFY_OPENAI_BASE_URL")
    google_api_key: str = Field(default="", alias="DOC_VERIFY_GOOGLE_API_KEY")
    llm_timeout_seconds: float = Field(default=45.0, alias="DOC_VERIFY_LLM_TIMEOUT_SECONDS")
    enable_llm_reasoning: bool = Field(default=True, alias="DOC_VERIFY_ENABLE_LLM_REASONING")

    # Platform operational flags
    idempotency_enabled: bool = Field(default=True, alias="DOC_VERIFY_IDEMPOTENCY_ENABLED")
    external_auth_enabled: bool = Field(default=False, alias="DOC_VERIFY_EXTERNAL_AUTH_ENABLED")
    enabled_agents: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_production_config(self) -> PlatformSettings:
        if self.app_env == "production":
            if not self.supabase_url or not (
                self.supabase_service_role_key or self.supabase_anon_key
            ):
                raise ValueError(
                    "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required in production."
                )
            if not self.platform_api_key:
                raise ValueError("DOC_VERIFY_API_KEY is required in production.")
        return self

    @property
    def supabase_key(self) -> str:
        return self.supabase_service_role_key or self.supabase_anon_key

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_key.strip())


@lru_cache(maxsize=1)
def get_platform_settings() -> PlatformSettings:
    """Return cached PlatformSettings singleton."""
    return PlatformSettings()
