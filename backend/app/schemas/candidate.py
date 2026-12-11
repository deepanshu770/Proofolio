"""Pydantic schemas for authenticated candidate profile, documents, GitHub, and insights."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.portfolio import CandidatePortfolioSchema

PDFSourceType = Literal["research_paper", "project_report", "architecture_doc"]
InsightCategory = Literal[
    "hardest_problem",
    "architecture_tradeoff",
    "target_role",
    "availability",
    "custom",
]


class CandidateMeResponse(BaseModel):
    """Authenticated candidate overview returned by GET /api/candidate/me."""

    candidate_id: UUID
    github_id: str
    github_username: str
    email: str | None
    slug: str
    is_published: bool
    profile_json: dict[str, Any]
    index_version: int
    document_counts: dict[str, int]


class CandidateProfileUpdateRequest(BaseModel):
    """Payload for updating portfolio JSON, slug, or publication status."""

    profile_json: CandidatePortfolioSchema | None = None
    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    is_published: bool | None = None

    @field_validator("slug")
    @classmethod
    def validate_slug_edges(cls, value: str | None) -> str | None:
        """Reject slugs that begin or end with a hyphen."""
        if value is not None and (value.startswith("-") or value.endswith("-")):
            raise ValueError("Slug cannot start or end with a hyphen.")
        return value


class DocumentResponse(BaseModel):
    """Serialized document metadata and ingestion status."""

    id: UUID
    source_type: str
    title: str
    s3_key: str | None
    source_url: str | None
    linked_project_name: str | None
    github_repo: str | None
    github_commit_sha: str | None
    status: str
    injection_flags: list[Any]
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class DocumentQueuedResponse(BaseModel):
    """Immediate response returned when a document ingestion job is queued."""

    document_id: UUID
    status: str
    title: str
    source_type: str


class GitHubRepoItem(BaseModel):
    """Repository summary returned by GET /api/candidate/github/repos."""

    full_name: str
    name: str
    description: str | None = None
    html_url: str
    default_branch: str
    private: bool
    updated_at: str | None = None


class GitHubSyncReposRequest(BaseModel):
    """Request to ingest Markdown docs from selected GitHub repositories."""

    repos: list[str] = Field(..., min_length=1, max_length=25)
    force: bool = False


class GitHubSyncReposResponse(BaseModel):
    """Response listing queued repo sync documents and unchanged skipped repos."""

    queued_documents: list[DocumentQueuedResponse]
    skipped_repos: list[str]


class CareerInsightCreateRequest(BaseModel):
    """Create or update a candidate career insight."""

    category: InsightCategory
    question_prompt: str = Field(..., min_length=3, max_length=255)
    answer_text: str = Field(..., min_length=5, max_length=10000)


class CareerInsightResponse(BaseModel):
    """Serialized career insight entry."""

    id: UUID
    document_id: UUID | None
    category: str
    question_prompt: str
    answer_text: str
    updated_at: datetime
