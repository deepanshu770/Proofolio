"""Application configuration loaded from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Typed application settings for database, storage, Gemini, auth, and telemetry."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE) if ROOT_ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # Database & Cache
    DATABASE_URL: str = "postgresql+asyncpg://prooffolio:prooffolio@localhost:5432/prooffolio"
    REDIS_URL: str = "redis://localhost:6379/0"

    # S3-Compatible Storage (blank S3_ENDPOINT_URL uses native AWS S3 + IAM role)
    S3_ENDPOINT_URL: str | None = ""
    S3_PUBLIC_ENDPOINT_URL: str | None = ""
    S3_BUCKET_NAME: str = "prooffolio-docs"
    S3_ADDRESSING_STYLE: Literal["auto", "path", "virtual"] = "auto"
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str = "ap-south-1"

    # Gemini API
    GEMINI_API_KEY: str = ""
    GEMINI_MAIN_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FAST_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-2"
    EMBEDDING_DIMENSIONS: int = 768

    # Auth & Security
    INTERNAL_API_SECRET: str = Field(..., min_length=16)
    BACKEND_JWT_SECRET: str = Field(..., min_length=16)
    BACKEND_JWT_ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    BACKEND_JWT_EXPIRE_SECONDS: int = 60 * 60 * 24 * 7
    GITHUB_TOKEN_ENCRYPTION_KEY: str
    DEV_AUTH_BYPASS: bool = False

    # CORS / App URLs
    NEXT_PUBLIC_API_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:3000"

    # Observability
    ENVIRONMENT: str = "local"
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["json", "console"] = "json"
    OTEL_ENABLED: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    LANGFUSE_ENABLED: bool = False
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_BASE_URL: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    # Gemini Token Pricing (USD per 1M tokens)
    GEMINI_MAIN_INPUT_COST_PER_1M: float = 0.15
    GEMINI_MAIN_OUTPUT_COST_PER_1M: float = 0.60
    GEMINI_FAST_INPUT_COST_PER_1M: float = 0.075
    GEMINI_FAST_OUTPUT_COST_PER_1M: float = 0.30
    GEMINI_EMBEDDING_COST_PER_1M: float = 0.025


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
