"""SQLAlchemy ORM models for Application Preparation, Approval, and Automation."""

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


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("profile_id", "job_id", name="uq_app_profile_job"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    job_content_hash: Mapped[str] = mapped_column(String(64))
    destination_url: Mapped[str] = mapped_column(String(1024))
    ats_platform: Mapped[str] = mapped_column(String(64), default="generic")
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    current_version_id: Mapped[UUID | None] = mapped_column()
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    version_lock: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ApplicationVersion(Base):
    __tablename__ = "application_versions"
    __table_args__ = (
        UniqueConstraint("application_id", "version_number", name="uq_app_ver_num"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    candidate_context_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_context_versions.id", ondelete="SET NULL")
    )
    form_schema_hash: Mapped[str] = mapped_column(String(64), default="")
    field_values_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApplicationQuestion(Base):
    __tablename__ = "application_questions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_versions.id", ondelete="CASCADE"), index=True
    )
    field_key: Mapped[str] = mapped_column(String(255))
    label: Mapped[str] = mapped_column(String(512))
    field_type: Mapped[str] = mapped_column(String(32), default="text")
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    options_json: Mapped[list] = mapped_column(JsonCol, default=list)
    sensitive_category: Mapped[str | None] = mapped_column(String(64))


class ApplicationAnswer(Base):
    __tablename__ = "application_answers"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_questions.id", ondelete="CASCADE"), unique=True
    )
    proposed_answer: Mapped[str] = mapped_column(Text, default="")
    confirmed_answer: Mapped[str | None] = mapped_column(Text)
    answer_source: Mapped[str] = mapped_column(String(32), default="unanswered")
    evidence_refs: Mapped[list] = mapped_column(JsonCol, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CandidateAnswerBank(Base):
    __tablename__ = "candidate_answer_bank"
    __table_args__ = (
        UniqueConstraint("profile_id", "canonical_key", name="uq_answer_bank_key"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    canonical_key: Mapped[str] = mapped_column(String(128))
    question_pattern: Mapped[str] = mapped_column(String(512))
    answer_text: Mapped[str] = mapped_column(Text)
    consent_reusable: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ApplicationApproval(Base):
    __tablename__ = "application_approvals"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    application_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_versions.id", ondelete="CASCADE")
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    approval_hash: Mapped[str] = mapped_column(String(64))
    declarations_accepted: Mapped[bool] = mapped_column(Boolean, default=True)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApplicationDocument(Base):
    __tablename__ = "application_documents"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_versions.id", ondelete="CASCADE"), index=True
    )
    document_type: Mapped[str] = mapped_column(String(24))
    resume_version_id: Mapped[UUID | None] = mapped_column()
    artifact_id: Mapped[UUID | None] = mapped_column()
    sha256_digest: Mapped[str] = mapped_column(String(64), default="")


class ApplicationRun(Base):
    __tablename__ = "application_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    run_type: Mapped[str] = mapped_column(String(24))  # inspect | submit
    status: Mapped[str] = mapped_column(String(24), default="queued")
    blocker_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApplicationEvent(Base):
    __tablename__ = "application_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str] = mapped_column(String(64), default="system")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SubmissionReceipt(Base):
    __tablename__ = "submission_receipts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True
    )
    run_id: Mapped[UUID] = mapped_column(ForeignKey("application_runs.id", ondelete="CASCADE"))
    confirmation_url: Mapped[str] = mapped_column(String(1024), default="")
    confirmation_text: Mapped[str] = mapped_column(Text, default="")
    artifact_key: Mapped[str] = mapped_column(String(512), default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
