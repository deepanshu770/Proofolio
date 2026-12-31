"""FastAPI application factory, lifecycle hooks, and health check endpoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.candidate import router as candidate_router
from app.api.internal import router as internal_router
from app.api.middleware import ObservabilityMiddleware
from app.api.public import router as public_router
from app.core.config import get_settings
from app.core.database import engine
from app.core.error_handlers import register_exception_handlers
from app.core.logging import setup_logging
from app.core.redis_client import close_redis_client
from app.core.tracing import get_tracer
from app.schemas.health import HealthResponse
from app.services.health_service import HealthCheckService


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage startup logging, telemetry flushing, and DB/Redis pool cleanup."""
    settings = get_settings()
    setup_logging(level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
    yield
    get_tracer().shutdown()
    await close_redis_client()
    await engine.dispose()


def create_app(health_service: HealthCheckService | None = None) -> FastAPI:
    """Create and configure the ProofFolio FastAPI application."""
    settings = get_settings()
    setup_logging(level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
    checker = health_service or HealthCheckService()

    is_prod = settings.ENVIRONMENT.strip().lower() == "production"
    app = FastAPI(
        title="ProofFolio API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    allowed_origins = [
        origin.strip().rstrip("/")
        for origin in settings.FRONTEND_URL.split(",")
        if origin.strip() and origin.strip() != "*"
    ]
    if not allowed_origins:
        allowed_origins = ["http://localhost:3000"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    app.add_middleware(ObservabilityMiddleware)
    register_exception_handlers(app)

    app.include_router(internal_router)
    app.include_router(candidate_router)
    app.include_router(public_router)

    @app.get("/ping", tags=["health"])
    async def ping() -> dict[str, str]:
        """Lightweight liveness probe for keep-alive monitors without touching DB/Redis/S3."""
        return {"status": "ok"}

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    async def health_check() -> JSONResponse:
        """Verify PostgreSQL pgvector, Redis, and S3 bucket availability."""
        result = await checker.check_all()
        body = HealthResponse(
            status="ok" if result.is_healthy else "degraded",
            postgres_pgvector=result.postgres_pgvector,
            redis=result.redis,
            s3_bucket=result.s3_bucket,
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK
            if result.is_healthy
            else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=body.model_dump(),
        )

    return app


app = create_app()
