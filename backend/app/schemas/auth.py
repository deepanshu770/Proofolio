"""Pydantic request and response schemas for internal Auth.js GitHub OAuth sync."""

from pydantic import BaseModel, Field


class GitHubSyncRequest(BaseModel):
    """Payload sent server-to-server from Auth.js v5 on GitHub OAuth sign-in."""

    github_id: str = Field(..., min_length=1, max_length=64)
    github_username: str = Field(..., min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=255)
    github_access_token: str = Field(..., min_length=1)


class GitHubSyncResponse(BaseModel):
    """Response returned to Auth.js v5 after candidate upsert."""

    candidate_id: str
    slug: str
    access_jwt: str
