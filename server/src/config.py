"""Centralized application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal, TypeVar

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from infrastructure.exceptions import ConfigurationError

T = TypeVar("T", bound=BaseModel)


class Settings(BaseSettings):
    """Application settings validated via Pydantic.

    Never expose secrets (JWT_SECRET_KEY, SUPABASE_SERVICE_ROLE_KEY, API keys)
    to frontend responses.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CredNexus Underwriting Desk"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = True
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"])

    # Database (Supabase PostgreSQL primary, SQLite allowed for isolated unit tests)
    database_url: str = "sqlite+aiosqlite:///./data/crednexus_local.db"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # Security & Auth
    jwt_secret_key: str = "dev-only-ephemeral-secret-key-change-in-production-64chars-minimum"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    rate_limit_requests_per_minute: int = 120

    # Primary LLM Configuration (GPT-OSS-120B via Ollama)
    llm_primary_provider: Literal["ollama", "openai_compatible", "deterministic_rules"] = "ollama"
    llm_primary_model: str = "gpt-oss:120b"
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2

    # Explicit Development Fallback (never switched silently without audit log)
    llm_fallback_provider: Literal["deterministic_rules", "openai_compatible"] = "deterministic_rules"
    llm_fallback_model: str = "crednexus-deterministic-v1"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""

    # Storage & Dataset paths
    file_storage_dir: Path = Path("./data/uploads")
    video_storage_dir: Path = Path("./data/video_sessions")
    cam_output_dir: Path = Path("./data/cams")
    max_upload_size_mb: int = 25
    dataset_dir: Path = Path("../dataset/crednexus_datasets")

    # Voice & Video Adapters (Sarvam + Pipecat)
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saarika:v2"
    sarvam_tts_model: str = "bulbul:v1"
    pipecat_enabled: bool = False

    # Agent2Agent (A2A) Protocol Configuration
    a2a_base_url: str = "http://127.0.0.1:8000"
    a2a_agent_card_path: str = "/.well-known/agent.json"
    a2a_rpc_path: str = "/a2a"
    a2a_timeout_seconds: int = 30

    # OCR & Document Intelligence Configuration (PaddleOCR-VL-1.6 Primary)
    ocr_primary_engine: Literal["paddleocr_vl"] = "paddleocr_vl"
    paddleocr_vl_pipeline_version: str = "v1.6"
    paddleocr_vl_model_dir: str = ""
    paddleocr_vl_device: str = "cpu"
    ocr_fallback_engine: Literal["none", "pymupdf_tesseract"] = "none"
    ocr_max_pages: int = 50
    ocr_request_timeout_seconds: int = 120
    ocr_max_concurrency: int = 2
    ocr_min_image_width: int = 200
    ocr_min_image_height: int = 200

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Settings:
        if self.app_env == "production":
            if self.jwt_secret_key.startswith("dev-only-") or len(self.jwt_secret_key) < 32:
                raise ValueError("JWT_SECRET_KEY must be a strong >=32 char secret in production.")
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not permitted in production; configure PostgreSQL DATABASE_URL.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


class PlatformSettings(BaseSettings):
    """Runtime settings for standalone/Supabase-backed agents (e.g., `doc_verify`)."""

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
def get_platform_settings() -> PlatformSettings:
    """Return cached PlatformSettings singleton."""
    return PlatformSettings()
