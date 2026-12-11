"""Pydantic schemas for the 3-step Agentic JD Fit & Gap Matrix pipeline."""

from typing import Literal

from pydantic import BaseModel, Field


class JDRequirementsExtraction(BaseModel):
    """Structured requirements extracted from a job description."""

    role_title: str
    must_have_requirements: list[str] = Field(default_factory=list, max_length=10)
    nice_to_have_requirements: list[str] = Field(default_factory=list, max_length=6)


class JDFitRequest(BaseModel):
    """Request body for POST /api/public/u/{slug}/jd-fit."""

    job_description: str = Field(..., min_length=20, max_length=15000)


class CitationRef(BaseModel):
    """Verified citation reference pointing to a retrieved chunk."""

    chunk_id: str
    section_label: str
    page_number: int | None = None
    source_url: str | None = None
    excerpt: str = ""


class RequirementEvidence(BaseModel):
    """Matched requirement with grounded explanation and citations."""

    requirement: str
    verdict: Literal["strong", "partial"]
    explanation: str
    citations: list[CitationRef] = Field(default_factory=list)


class MissingGap(BaseModel):
    """Job requirement lacking verified candidate evidence."""

    requirement: str
    reason_missing: str


class InterviewQuestion(BaseModel):
    """Tailored technical interview question anchored to candidate artifacts."""

    question: str
    anchored_project_or_paper: str
    what_to_listen_for: str
    citations: list[CitationRef] = Field(default_factory=list)


class JDFitResponse(BaseModel):
    """Complete Agentic JD Fit & Gap Matrix output."""

    role_title: str
    overall_summary: str
    strong_evidence: list[RequirementEvidence] = Field(default_factory=list)
    partial_evidence: list[RequirementEvidence] = Field(default_factory=list)
    missing_gaps: list[MissingGap] = Field(default_factory=list)
    interview_questions: list[InterviewQuestion] = Field(default_factory=list)
    markdown_export: str
