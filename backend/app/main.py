import secrets
from contextlib import asynccontextmanager

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app.api.candidate import router as candidate_router
from app.api.internal import router as internal_router
from app.api.middleware import ObservabilityMiddleware
from app.api.public import router as public_router
from app.core.config import get_settings
from app.core.database import check_database_health, engine
from app.core.logging import setup_logging
from app.core.metrics import render_prometheus_metrics
from app.core.redis_client import check_redis_health, close_redis_client
from app.core.s3_client import S3StorageService
from app.core.tracing import get_tracer
from app.schemas.health import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage startup logging, telemetry flushing, and DB/Redis pool cleanup."""
    settings = get_settings()
    setup_logging(level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
    yield
    get_tracer().shutdown()
    await close_redis_client()
    await engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the ProofFolio FastAPI application."""
    settings = get_settings()
    setup_logging(level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)

    app = FastAPI(
        title="ProofFolio API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_URL],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(ObservabilityMiddleware)

    app.include_router(internal_router)
    app.include_router(candidate_router)
    app.include_router(public_router)

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics(request: Request) -> Response:
        """Expose Prometheus exposition metrics with optional bearer token protection."""
        current_settings = get_settings()
        if not current_settings.METRICS_ENABLED:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"detail": "Metrics disabled."},
            )

        expected_token = current_settings.METRICS_BEARER_TOKEN.strip()
        if expected_token:
            auth_header = request.headers.get("authorization", "")
            prefix = "bearer "
            provided_token = (
                auth_header[len(prefix) :].strip()
                if auth_header.lower().startswith(prefix)
                else ""
            )
            if not provided_token or not secrets.compare_digest(provided_token, expected_token):
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Invalid or missing metrics bearer token."},
                )

        payload, content_type = render_prometheus_metrics()
        return Response(content=payload, media_type=content_type)

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    async def health_check() -> JSONResponse:
        """Verify PostgreSQL pgvector, Redis, and S3 bucket availability."""
        pg_ok = False
        redis_ok = False
        s3_ok = False

        try:
            pg_ok = await check_database_health()
        except (SQLAlchemyError, OSError):
            pg_ok = False

        try:
            redis_ok = await check_redis_health()
        except (RedisError, OSError):
            redis_ok = False

        try:
            s3_ok = await S3StorageService().check_bucket_access()
        except (BotoCoreError, ClientError, OSError):
            s3_ok = False

        all_ok = pg_ok and redis_ok and s3_ok
        body = HealthResponse(
            status="ok" if all_ok else "degraded",
            postgres_pgvector=pg_ok,
            redis=redis_ok,
            s3_bucket=s3_ok,
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=body.model_dump(),
        )

    return app


app = create_app()
