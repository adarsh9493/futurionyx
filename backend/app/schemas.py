"""Pydantic request/response schemas (input validation at the API boundary)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    employer: str = ""
    title: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    is_current: bool = False
    bullets: list[str] = Field(default_factory=list)
    summary: str = ""


class EducationEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    location: str = ""
    year: str = ""


class CertificationEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = ""
    issuer: str = ""
    year: str = ""


class ProfilePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    website: str = ""
    current_title: str = ""
    years_experience: float | None = None
    summary: str = ""
    career_objectives: str = ""
    work_experience: list[WorkEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    nontechnical_skills: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    industries_worked: list[str] = Field(default_factory=list)
    target_industries: list[str] = Field(default_factory=list)
    target_job_titles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_authorization: str = ""
    sponsorship_needed: str = ""
    onboarding_completed: bool = False
    onboarding_step: int = 0

    @field_validator("years_experience")
    @classmethod
    def _valid_years(cls, v: float | None) -> float | None:
        if v is None:
            return v
        if v < 0 or v > 70:
            raise ValueError("Years of experience must be between 0 and 70.")
        return v

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        v = (v or "").strip()
        if v and ("@" not in v or "." not in v.split("@")[-1] or " " in v):
            raise ValueError("Enter a valid email address.")
        return v


class ProfileImportRequest(BaseModel):
    resume_id: str | None = None
    version_id: str | None = None
    overwrite: bool = False


class ResumeCreateFromProfile(BaseModel):
    title: str | None = None


class ResumeRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    category: str = "experience"
    title: str | None = None
    statement: str = Field(min_length=3, max_length=2000)
    detail: str | None = None
    skills: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    metrics_text: str | None = None
    source_excerpt: str | None = None

    @field_validator("category")
    @classmethod
    def _valid_category(cls, v: str) -> str:
        allowed = {"experience", "achievement", "responsibility", "skill", "tool", "technology", "project", "metric", "result", "education", "certification"}
        v = (v or "experience").strip().lower()
        if v not in allowed:
            raise ValueError(f"Category must be one of: {', '.join(sorted(allowed))}")
        return v


class EvidenceUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    category: str | None = None
    title: str | None = None
    statement: str | None = None
    detail: str | None = None
    skills: list[str] | None = None
    tools: list[str] | None = None
    metrics_text: str | None = None
    verification_status: str | None = None


class DiscoverySessionCreate(BaseModel):
    target_context: str | None = Field(default=None, max_length=200)


class DiscoveryRespondRequest(BaseModel):
    content: str = Field(min_length=1, max_length=6000)


class ProposalEdit(BaseModel):
    category: str | None = None
    title: str | None = None
    statement: str | None = None
    detail: str | None = None
    skills: list[str] | None = None
    tools: list[str] | None = None
    metrics_text: str | None = None


class ProposalReviewRequest(BaseModel):
    action: Literal["approve", "reject"]
    edited: ProposalEdit | None = None


class JobCreateRequest(BaseModel):
    employer: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=160)
    location: str = ""
    employment_type: str = ""
    description: str = Field(min_length=40, max_length=60000)
    source_type: Literal["manual", "research"] = "manual"
    source_name: str = ""
    source_url: str = ""
    retrieved_at: str | None = None
    posted_at: str | None = None
    valid_through: str | None = None
    status: str | None = None
    status_note: str | None = None


class JobSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    source: Literal["arbeitnow", "remotive"] = "arbeitnow"
    limit: int = Field(default=8, ge=1, le=20)


class JobMatchRequest(BaseModel):
    resume_id: str | None = None
    version_id: str | None = None


class GapAnalysisRequest(BaseModel):
    industry_id: str
    role: str | None = None


class RoadmapCreateRequest(BaseModel):
    industry_id: str
    role: str | None = None


class RoadmapItemUpdate(BaseModel):
    done: bool


class CareerDirectionRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    industry_id: str | None = Field(default=None, max_length=80)
    role: str | None = Field(default=None, max_length=140)
    custom_label: str | None = Field(default=None, max_length=120)


class MasterImprovementRequest(CareerDirectionRequest):
    """Optional career-direction override for a master resume assessment.

    When no direction fields are supplied the saved master-resume direction is used.
    """


class StudioTarget(BaseModel):
    model_config = ConfigDict(extra="ignore")
    job_id: str | None = None
    industry_id: str | None = None
    role: str | None = None
    label: str | None = None


class StudioChangeSetRequest(BaseModel):
    resume_id: str | None = None
    version_id: str | None = None
    target_type: Literal["role", "industry", "job"] = "role"
    target: StudioTarget = Field(default_factory=StudioTarget)
    instructions: str | None = Field(default=None, max_length=1000)


class ChangeReviewRequest(BaseModel):
    action: Literal["accept", "reject", "reset"]
    proposed_text: str | None = Field(default=None, max_length=6000)


class AISettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    clear_api_key: bool | None = None
    external_ai_consent: bool | None = None


class DeleteDataRequest(BaseModel):
    confirm: str
