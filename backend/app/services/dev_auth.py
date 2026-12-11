"""Shared development-only mock candidate bootstrap for local auth bypass."""

import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.candidate import Candidate
from app.schemas.portfolio import (
    CandidatePortfolioSchema,
    EducationItem,
    ExperienceItem,
    LinksSchema,
    ProjectItem,
    SkillGroup,
)

DEV_BYPASS_ENVIRONMENTS = ("local", "development")
DEV_MOCK_GITHUB_ID = "dev-mock-user"
DEV_MOCK_GITHUB_USERNAME = "dev-candidate"
DEV_MOCK_SLUG = "dev-candidate"
DEV_MOCK_EMAIL = "dev@prooffolio.local"


def is_dev_auth_bypass_enabled(settings: Settings | None = None) -> bool:
    """Return True only when DEV_AUTH_BYPASS is enabled in a local/development environment."""
    cfg = settings or get_settings()
    return bool(cfg.DEV_AUTH_BYPASS and cfg.ENVIRONMENT in DEV_BYPASS_ENVIRONMENTS)


def build_dev_mock_profile() -> dict[str, Any]:
    """Build a rich default portfolio payload conforming to `CandidatePortfolioSchema`."""
    portfolio = CandidatePortfolioSchema(
        full_name="Dev Candidate",
        headline="Senior Full-Stack & AI Systems Engineer",
        summary=(
            "Mock local-development portfolio for ProofFolio. Experienced in building "
            "citation-grounded RAG pipelines, distributed Python backends, and modern "
            "Next.js applications."
        ),
        location="Bengaluru, India",
        links=LinksSchema(
            github_url="https://github.com/dev-candidate",
            linkedin_url="https://linkedin.com/in/dev-candidate",
            website_url="https://prooffolio.local",
            email=DEV_MOCK_EMAIL,
        ),
        skill_groups=[
            SkillGroup(
                domain="Backend & Data",
                skills=["Python", "FastAPI", "PostgreSQL", "pgvector", "Redis", "SQLAlchemy"],
            ),
            SkillGroup(
                domain="AI & Retrieval",
                skills=["Gemini API", "Hybrid RAG", "Vector Search", "Prompt Guardrails"],
            ),
            SkillGroup(
                domain="Frontend & Cloud",
                skills=["TypeScript", "Next.js", "React", "Docker", "AWS S3"],
            ),
        ],
        experience=[
            ExperienceItem(
                company="ProofFolio Labs",
                role="Staff Software Engineer",
                period="2023 - Present",
                location="Bengaluru, India",
                highlights=[
                    "Architected multi-tenant pgvector hybrid search serving sub-150ms P95 queries.",
                    "Implemented strict citation verification and prompt-injection sanitization.",
                ],
                technologies=["Python", "FastAPI", "PostgreSQL", "pgvector", "Redis"],
            ),
            ExperienceItem(
                company="CloudScale Systems",
                role="Senior Backend Engineer",
                period="2020 - 2023",
                location="Remote",
                highlights=[
                    "Scaled event-driven ingestion pipelines to 50k+ documents/day using S3 and async workers.",
                    "Led migration to containerized microservices with zero-downtime blue/green deploys.",
                ],
                technologies=["Python", "Docker", "AWS S3", "PostgreSQL"],
            ),
        ],
        projects=[
            ProjectItem(
                name="ProofFolio Engine",
                tagline="Citation-grounded AI portfolio and recruiter Q&A platform",
                period="2025",
                repo_url="https://github.com/dev-candidate/prooffolio",
                live_url="http://localhost:3000/u/dev-candidate",
                highlights=[
                    "Streams SSE recruiter chat grounded in verified resume and GitHub chunk citations.",
                    "Generates structured JD fit evaluations with transparent evidence gaps.",
                ],
                technologies=["FastAPI", "Next.js", "pgvector", "Gemini"],
            ),
            ProjectItem(
                name="VectorPulse",
                tagline="Hybrid BM25 + semantic retrieval benchmarking suite",
                period="2024",
                repo_url="https://github.com/dev-candidate/vectorpulse",
                highlights=[
                    "Reduced retrieval hallucinations by 64% using RRF fusion and score thresholds.",
                ],
                technologies=["Python", "PostgreSQL", "OpenTelemetry"],
            ),
        ],
        education=[
            EducationItem(
                institution="National Institute of Technology",
                degree="B.Tech in Computer Science and Engineering",
                period="2016 - 2020",
                details=["Focused on distributed systems, databases, and machine learning."],
            )
        ],
        publications_or_achievements=[
            "Speaker on Production Citation-Grounded RAG Architectures (2025)",
            "Open-source contributor to async Python database and vector search tooling",
        ],
    )
    return portfolio.model_dump()


async def upsert_dev_mock_candidate(db: AsyncSession) -> Candidate:
    """Idempotently fetch or create the local-dev mock candidate."""
    result = await db.execute(select(Candidate).where(Candidate.github_id == DEV_MOCK_GITHUB_ID))
    candidate = result.scalar_one_or_none()

    if candidate is None:
        slug_conflict = await db.execute(
            select(Candidate.id).where(Candidate.slug == DEV_MOCK_SLUG)
        )
        slug = (
            DEV_MOCK_SLUG
            if slug_conflict.scalar_one_or_none() is None
            else f"{DEV_MOCK_SLUG}-{secrets.token_hex(2)}"
        )
        candidate = Candidate(
            github_id=DEV_MOCK_GITHUB_ID,
            github_username=DEV_MOCK_GITHUB_USERNAME,
            email=DEV_MOCK_EMAIL,
            slug=slug,
            is_published=True,
            profile_json=build_dev_mock_profile(),
        )
        db.add(candidate)
        try:
            await db.commit()
            await db.refresh(candidate)
            return candidate
        except IntegrityError:
            await db.rollback()
            retry = await db.execute(
                select(Candidate).where(Candidate.github_id == DEV_MOCK_GITHUB_ID)
            )
            existing = retry.scalar_one_or_none()
            if existing is None:
                raise
            candidate = existing

    if not candidate.profile_json:
        candidate.profile_json = build_dev_mock_profile()
        await db.commit()
        await db.refresh(candidate)

    return candidate
