from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response verifying Postgres+pgvector, Redis, and S3."""

    status: str
    postgres_pgvector: bool
    redis: bool
    s3_bucket: bool
