"""Centralized settings & YAML configuration loader for the multi-agent backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal, TypeVar

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.exceptions import ConfigurationError

T = TypeVar("T", bound=BaseModel)


class PlatformSettings(BaseSettings):
    """Unified runtime settings loaded from environment variables / `.env`."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CredNexus Multi-Agent Underwriting API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = False
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )
    api_key: str = Field(default="", alias="DOC_VERIFY_API_KEY")

    # Supabase
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_anon_key: str = ""
    supabase_timeout_seconds: float = 15.0
    supabase_max_retries: int = 2

    # LLM defaults (Agno)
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

    # Operational flags
    idempotency_enabled: bool = Field(default=True, alias="DOC_VERIFY_IDEMPOTENCY_ENABLED")
    external_auth_enabled: bool = Field(default=False, alias="DOC_VERIFY_EXTERNAL_AUTH_ENABLED")

    @model_validator(mode="after")
    def _validate_production(self) -> PlatformSettings:
        if self.app_env == "production":
            if not self.supabase_url or not self.supabase_key:
                raise ValueError(
                    "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required in production."
                )
            if not self.api_key:
                raise ValueError("DOC_VERIFY_API_KEY is required in production.")
        return self

    @property
    def supabase_key(self) -> str:
        return self.supabase_service_role_key or self.supabase_anon_key

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_key.strip())


def load_yaml_config(path: str | Path, schema: type[T]) -> T:
    """Load a YAML file and validate it against a Pydantic schema."""
    target = Path(path)
    if not target.exists():
        raise ConfigurationError(f"Configuration file not found: {target}")
    try:
        raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ConfigurationError(f"YAML root must be a mapping: {target}")
        return schema.model_validate(raw)
    except ConfigurationError:
        raise
    except Exception as exc:
        raise ConfigurationError(f"Failed to parse {target}: {exc}") from exc


@lru_cache(maxsize=1)
def get_settings() -> PlatformSettings:
    """Return cached PlatformSettings singleton."""
    return PlatformSettings()
