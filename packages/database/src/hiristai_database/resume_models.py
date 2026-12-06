"""SQLAlchemy ORM models for Resume Studio, Tailoring, ATS Assessments, Cover Letters, and Artifacts."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

JsonCol = JSON().with_variant(JSONB(), "postgresql")


class ResumeTemplate(Base):
    __tablename__ = "resume_templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str] = mapped_column(String(32), default="single_column")
    ats_safe: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    version: Mapped[str] = mapped_column(String(16), default="v1", server_default="v1")
    default_layout: Mapped[dict] = mapped_column(JsonCol, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    is_master: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    locked_sections: Mapped[list] = mapped_column(JsonCol, default=list)
    template_id: Mapped[str] = mapped_column(String(64), default="onyx", server_default="onyx")
    current_version_id: Mapped[UUID | None] = mapped_column()
    version_lock: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ResumeVersion(Base):
    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("resume_id", "version_number", name="uq_resume_ver_num"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    resume_id: Mapped[UUID] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    parent_version_id: Mapped[UUID | None] = mapped_column()
    candidate_context_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_context_versions.id", ondelete="SET NULL")
    )
    target_job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    job_content_hash: Mapped[str | None] = mapped_column(String(64))
    template_id: Mapped[str] = mapped_column(String(64), default="onyx", server_default="onyx")
    template_version: Mapped[str] = mapped_column(String(16), default="v1", server_default="v1")
    content_json: Mapped[dict] = mapped_column(JsonCol)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TailoringRun(Base):
    __tablename__ = "tailoring_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    resume_id: Mapped[UUID] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"))
    master_resume_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("resume_versions.id", ondelete="CASCADE")
    )
    target_job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    job_content_hash: Mapped[str] = mapped_column(String(64))
    candidate_context_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_context_versions.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(24), default="queued", server_default="queued")
    prompt_version: Mapped[str] = mapped_column(String(16), default="v1", server_default="v1")
    policy_version: Mapped[str] = mapped_column(String(16), default="v1", server_default="v1")
    model_used: Mapped[str | None] = mapped_column(String(128))
    cost_usd: Mapped[float | None] = mapped_column(Float)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResumeSuggestion(Base):
    __tablename__ = "resume_suggestions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tailoring_run_id: Mapped[UUID] = mapped_column(
        ForeignKey("tailoring_runs.id", ondelete="CASCADE"), index=True
    )
    section_key: Mapped[str] = mapped_column(String(64))
    item_id: Mapped[str | None] = mapped_column(String(128))
    field_path: Mapped[str] = mapped_column(String(255))
    before_text: Mapped[str] = mapped_column(Text)
    after_text: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text)
    evidence_refs: Mapped[list] = mapped_column(JsonCol, default=list)
    status: Mapped[str] = mapped_column(String(24), default="pending", server_default="pending")
    edited_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ResumeAssessment(Base):
    __tablename__ = "resume_assessments"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    resume_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("resume_versions.id", ondelete="CASCADE"), index=True
    )
    target_job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    policy_version: Mapped[str] = mapped_column(String(16), default="v1", server_default="v1")
    keyword_coverage: Mapped[float | None] = mapped_column(Float)
    skills_coverage: Mapped[float | None] = mapped_column(Float)
    title_match: Mapped[float | None] = mapped_column(Float)
    section_completeness: Mapped[float | None] = mapped_column(Float)
    date_consistency: Mapped[float | None] = mapped_column(Float)
    overall_alignment: Mapped[float] = mapped_column(Float)
    parseability_score: Mapped[float | None] = mapped_column(Float)
    readability_issues: Mapped[list] = mapped_column(JsonCol, default=list)
    matched_keywords: Mapped[list] = mapped_column(JsonCol, default=list)
    missing_keywords: Mapped[list] = mapped_column(JsonCol, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CoverLetter(Base):
    __tablename__ = "cover_letters"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    target_job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    resume_id: Mapped[UUID | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(255))
    current_version_id: Mapped[UUID | None] = mapped_column()
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CoverLetterVersion(Base):
    __tablename__ = "cover_letter_versions"
    __table_args__ = (
        UniqueConstraint("cover_letter_id", "version_number", name="uq_cl_ver_num"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cover_letter_id: Mapped[UUID] = mapped_column(
        ForeignKey("cover_letters.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    candidate_context_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_context_versions.id", ondelete="SET NULL")
    )
    tone: Mapped[str] = mapped_column(String(32), default="professional", server_default="professional")
    recipient_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    recipient_company: Mapped[str] = mapped_column(String(200), default="", server_default="")
    body_text: Mapped[str] = mapped_column(Text)
    evidence_refs: Mapped[list] = mapped_column(JsonCol, default=list)
    prompt_version: Mapped[str] = mapped_column(String(16), default="v1", server_default="v1")
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentArtifact(Base):
    __tablename__ = "document_artifacts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    document_type: Mapped[str] = mapped_column(String(24))
    version_id: Mapped[UUID] = mapped_column(index=True)
    format: Mapped[str] = mapped_column(String(16))
    object_key: Mapped[str] = mapped_column(String(512))
    sha256_digest: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    docling_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    docling_text_ratio: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
