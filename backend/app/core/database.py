"""Async SQLAlchemy engine, session factory, and PostgreSQL health probe."""

from collections.abc import AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base SQLAlchemy ORM declarative class shared by all models."""


def normalize_asyncpg_database_url(database_url: str) -> str:
    """Normalize standard PostgreSQL URLs (e.g., Neon) for SQLAlchemy + asyncpg."""
    url = database_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlsplit(url)
    if not parsed.query:
        return url

    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    cleaned_pairs: list[tuple[str, str]] = []
    has_ssl = any(k.lower() == "ssl" for k, _ in query_pairs)
    ssl_mode_value: str | None = None

    for key, value in query_pairs:
        lower_key = key.lower()
        if lower_key == "sslmode":
            ssl_mode_value = value.strip().lower()
            continue
        if lower_key == "channel_binding":
            # asyncpg does not accept libpq's channel_binding parameter.
            continue
        cleaned_pairs.append((key, value))

    if not has_ssl and ssl_mode_value in {"require", "verify-ca", "verify-full"}:
        cleaned_pairs.append(("ssl", "require"))

    return urlunsplit(parsed._replace(query=urlencode(cleaned_pairs)))


def create_engine_from_settings() -> AsyncEngine:
    """Create and configure the async SQLAlchemy engine from current settings."""
    settings = get_settings()
    return create_async_engine(
        normalize_asyncpg_database_url(settings.DATABASE_URL),
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=10,
        max_overflow=20,
    )


engine: AsyncEngine = create_engine_from_settings()
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session scoped to a single FastAPI request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database_health() -> bool:
    """Verify PostgreSQL connectivity and that the pgvector extension is installed."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        )
        return bool(result.scalar())
