from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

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
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str = "ap-south-1"

    # Gemini API
    GEMINI_API_KEY: str = ""
    GEMINI_MAIN_MODEL: str = "gemini-3.8-flash"
    GEMINI_FAST_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-2"
    EMBEDDING_DIMENSIONS: int = 768

    # Auth & Security
    INTERNAL_API_SECRET: str = Field(..., min_length=16)
    BACKEND_JWT_SECRET: str = Field(..., min_length=16)
    BACKEND_JWT_ALGORITHM: str = "HS256"
    BACKEND_JWT_EXPIRE_SECONDS: int = 60 * 60 * 24 * 7
    GITHUB_TOKEN_ENCRYPTION_KEY: str

    # CORS / App URLs
    NEXT_PUBLIC_API_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:3000"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
