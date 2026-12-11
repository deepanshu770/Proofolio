"""Pydantic schemas representing a candidate's structured JSON portfolio."""

from pydantic import BaseModel, Field


class LinksSchema(BaseModel):
    """External profile and contact links extracted from a candidate resume."""

    github_url: str | None = None
    linkedin_url: str | None = None
    website_url: str | None = None
    email: str | None = None


class SkillGroup(BaseModel):
    """Grouped technical skills by domain."""

    domain: str
    skills: list[str] = Field(default_factory=list)


class ExperienceItem(BaseModel):
    """Single work experience entry."""

    company: str
    role: str
    period: str
    location: str | None = None
    highlights: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    """Single engineering project entry."""

    name: str
    tagline: str
    period: str | None = None
    repo_url: str | None = None
    live_url: str | None = None
    highlights: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class EducationItem(BaseModel):
    """Single education entry."""

    institution: str
    degree: str
    period: str
    details: list[str] = Field(default_factory=list)


class CandidatePortfolioSchema(BaseModel):
    """Validated JSON portfolio schema stored in candidates.profile_json."""

    full_name: str
    headline: str
    summary: str
    location: str | None = None
    links: LinksSchema = Field(default_factory=LinksSchema)
    skill_groups: list[SkillGroup] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    publications_or_achievements: list[str] = Field(default_factory=list)
