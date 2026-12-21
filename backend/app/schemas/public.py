"""Pydantic schemas for zero-login public portfolio, RAG chat, and SSE citations."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ChatScope = Literal["all", "resume_insights", "github", "papers"]
ChatRole = Literal["user", "assistant"]


class ChatHistoryMessage(BaseModel):
    """Single prior conversation turn sent for bounded multi-turn context."""

    role: ChatRole
    content: str = Field(..., min_length=1, max_length=2000)


class PublicDocumentItem(BaseModel):
    """Downloadable or linkable candidate document exposed on public portfolio."""

    id: UUID
    source_type: str
    title: str
    linked_project_name: str | None = None
    github_repo: str | None = None
    source_url: str | None = None
    download_url: str | None = None


class PublicPortfolioResponse(BaseModel):
    """Zero-login SSR portfolio payload returned by GET /api/public/u/{slug}."""

    slug: str
    github_username: str
    profile_json: dict[str, Any]
    documents: list[PublicDocumentItem]
    starter_prompts: list[str]


class PublicChatRequest(BaseModel):
    """Recruiter RAG chat request payload."""

    query: str = Field(..., min_length=1, max_length=2000)
    scope: ChatScope = "all"
    session_id: str | None = Field(default=None, max_length=128)
    history: list[ChatHistoryMessage] = Field(default_factory=list, max_length=12)


class CitationInfo(BaseModel):
    """Source metadata sent in the SSE citations event."""

    chunk_id: str
    document_id: str
    source_type: str
    section_label: str
    page_number: int | None = None
    excerpt: str
    source_url: str | None = None
