"""Readiness probe orchestration across PostgreSQL pgvector, Redis, and S3 storage."""

from collections.abc import Awaitable, Callable

from botocore.exceptions import BotoCoreError, ClientError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import check_database_health
from app.core.logging import get_logger
from app.core.redis_client import check_redis_health
from app.core.s3_client import S3StorageService
from app.domain.models import HealthCheckResult
from app.domain.ports import ObjectStoragePort

logger = get_logger(__name__)


class HealthCheckService:
    """Checks backing infrastructure readiness while isolating driver exceptions."""

    def __init__(
        self,
        *,
        db_probe: Callable[[], Awaitable[bool]] = check_database_health,
        redis_probe: Callable[[], Awaitable[bool]] = check_redis_health,
        storage_factory: Callable[[], ObjectStoragePort] = S3StorageService,
    ) -> None:
        """Initialize readiness probes with injectable infrastructure abstractions."""
        self._db_probe = db_probe
        self._redis_probe = redis_probe
        self._storage_factory = storage_factory

    async def _probe_safe(
        self,
        dependency: str,
        probe: Callable[[], Awaitable[bool]],
        handled_errors: tuple[type[Exception], ...],
    ) -> bool:
        """Run a single dependency probe and return `False` on expected transport errors."""
        try:
            return bool(await probe())
        except handled_errors as exc:
            logger.warning("health_check_dependency_failed", dependency=dependency, error=str(exc))
            return False

    async def check_all(self) -> HealthCheckResult:
        """Verify PostgreSQL pgvector, Redis, and S3 bucket accessibility."""
        pg_ok = await self._probe_safe(
            "postgres",
            self._db_probe,
            (SQLAlchemyError, OSError),
        )
        redis_ok = await self._probe_safe(
            "redis",
            self._redis_probe,
            (RedisError, OSError),
        )
        s3_ok = await self._probe_safe(
            "s3",
            lambda: self._storage_factory().check_bucket_access(),
            (BotoCoreError, ClientError, OSError),
        )
        return HealthCheckResult(
            postgres_pgvector=pg_ok,
            redis=redis_ok,
            s3_bucket=s3_ok,
        )
