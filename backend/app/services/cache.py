"""Shared fail-open Redis JSON cache adapter and versioned cache-key builder."""

import hashlib
import json
from typing import Any
from uuid import UUID

import redis.asyncio as aioredis
from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError

from app.core.logging import get_logger

logger = get_logger(__name__)


def build_versioned_cache_key(
    prefix: str,
    candidate_id: UUID,
    index_version: int,
    raw_text: str,
    *middle_parts: str,
) -> str:
    """Build a SHA-256 versioned cache key invalidated automatically on `index_version` bumps."""
    normalized = " ".join(raw_text.strip().lower().split())
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:32]
    segments = [prefix, str(candidate_id), f"v{index_version}", *middle_parts, digest]
    return ":".join(segments)


class RedisJsonCache:
    """Fail-open Redis cache adapter implementing `CachePort` and Pydantic serialization."""

    def __init__(self, redis_client: aioredis.Redis) -> None:
        """Bind an async Redis client."""
        self._redis = redis_client

    async def get_json(self, key: str) -> Any | None:
        """Fetch and parse a JSON object from Redis, returning `None` on miss or error."""
        try:
            raw_value = await self._redis.get(key)
        except RedisError as exc:
            logger.warning("redis_cache_read_failed", key=key, error=str(exc))
            return None
        if not raw_value:
            return None
        try:
            parsed = json.loads(raw_value)
            return parsed if isinstance(parsed, dict) else None
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            logger.warning("redis_cache_corrupt", key=key, error=str(exc))
            return None

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Serialize `value` to JSON and store in Redis with `ttl_seconds`, failing open."""
        try:
            await self._redis.set(
                key,
                json.dumps(value, ensure_ascii=False),
                ex=ttl_seconds,
            )
        except RedisError as exc:
            logger.warning("redis_cache_write_failed", key=key, error=str(exc))

    async def get_model[ModelT: BaseModel](
        self,
        key: str,
        model_cls: type[ModelT],
    ) -> ModelT | None:
        """Fetch and validate a cached Pydantic model from Redis, returning `None` on error."""
        try:
            raw_value = await self._redis.get(key)
            if not raw_value:
                return None
            return model_cls.model_validate_json(raw_value)
        except (RedisError, ValidationError, ValueError) as exc:
            logger.warning("redis_model_cache_read_failed", key=key, error=str(exc))
            return None

    async def set_model(self, key: str, model: BaseModel, ttl_seconds: int) -> None:
        """Serialize a Pydantic model to JSON and store in Redis with `ttl_seconds`."""
        try:
            await self._redis.set(key, model.model_dump_json(), ex=ttl_seconds)
        except RedisError as exc:
            logger.warning("redis_model_cache_write_failed", key=key, error=str(exc))
