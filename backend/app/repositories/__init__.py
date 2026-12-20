"""Data-access repositories encapsulating SQLAlchemy, pgvector, and FTS queries."""

from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.candidate_repo import CandidateRepository
from app.repositories.career_insight_repo import CareerInsightRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.retrieval_repo import RetrievalRepository

__all__ = [
    "AnalyticsRepository",
    "CandidateRepository",
    "CareerInsightRepository",
    "DocumentRepository",
    "RetrievalRepository",
]
