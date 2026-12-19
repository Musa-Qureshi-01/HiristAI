"""Database models for Application Tracker, Interviews, Assessments, and Career Calendar (TASK-09B)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

JsonCol = JSONB().with_variant(
    __import__("sqlalchemy").JSON(),
    "sqlite",
)


class ApplicationTrackingRecord(Base):
    __tablename__ = "application_tracking_records"
    __table_args__ = (Index("ix_app_tracking_profile_stage", "profile_id", "outcome_stage"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    application_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), unique=True
    )
    job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL")
    )
    provenance: Mapped[str] = mapped_column(String(32), default="hirist_submitted")  # hirist_submitted | candidate_external
    company_name: Mapped[str] = mapped_column(String(255))
    job_title: Mapped[str] = mapped_column(String(255))
    location: Mapped[str] = mapped_column(String(255), default="")
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    source_name: Mapped[str] = mapped_column(String(128), default="HiristAI")
    outcome_stage: Mapped[str] = mapped_column(String(32), default="APPLIED")
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resume_version_id: Mapped[UUID | None] = mapped_column()
    cover_letter_id: Mapped[UUID | None] = mapped_column()
    version_lock: Mapped[int] = mapped_column(Integer, default=1)
    is_uncertain_submission: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RecruitmentOutcomeEvent(Base):
    __tablename__ = "recruitment_outcome_events"
    __table_args__ = (Index("ix_outcome_events_tracking", "tracking_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tracking_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_tracking_records.id", ondelete="CASCADE")
    )
    from_stage: Mapped[str | None] = mapped_column(String(32))
    to_stage: Mapped[str] = mapped_column(String(32))
    actor_type: Mapped[str] = mapped_column(String(32), default="candidate")  # candidate | employer_response | system
    source_classification_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("response_classifications.id", ondelete="SET NULL")
    )
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApplicationNote(Base):
    __tablename__ = "application_notes"
    __table_args__ = (Index("ix_app_notes_tracking", "tracking_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tracking_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_tracking_records.id", ondelete="CASCADE")
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class InterviewRound(Base):
    __tablename__ = "interview_rounds"
    __table_args__ = (Index("ix_interview_rounds_profile_start", "profile_id", "starts_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tracking_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_tracking_records.id", ondelete="CASCADE")
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    round_number: Mapped[int] = mapped_column(Integer, default=1)
    interview_type: Mapped[str] = mapped_column(String(48), default="technical")
    title: Mapped[str] = mapped_column(String(255))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    original_timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    status: Mapped[str] = mapped_column(String(24), default="PROPOSED")  # PROPOSED|SCHEDULED|RESCHEDULED|COMPLETED|CANCELLED|NO_SHOW
    meeting_platform: Mapped[str] = mapped_column(String(64), default="")
    meeting_url: Mapped[str] = mapped_column(String(1024), default="")
    location: Mapped[str] = mapped_column(String(255), default="")
    interviewer_info: Mapped[str] = mapped_column(String(512), default="")
    prep_notes: Mapped[str] = mapped_column(Text, default="")
    source_classification_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("response_classifications.id", ondelete="SET NULL")
    )
    needs_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (Index("ix_assessments_profile_deadline", "profile_id", "deadline_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tracking_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_tracking_records.id", ondelete="CASCADE")
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    assessment_type: Mapped[str] = mapped_column(String(48), default="coding")
    title: Mapped[str] = mapped_column(String(255))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    original_timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    assessment_url: Mapped[str] = mapped_column(String(1024), default="")
    instructions: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="PENDING")  # PENDING|IN_PROGRESS|COMPLETED|EXPIRED|CANCELLED
    source_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("recruitment_messages.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CareerEvent(Base):
    __tablename__ = "career_events"
    __table_args__ = (Index("ix_career_events_profile_range", "profile_id", "starts_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    tracking_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("application_tracking_records.id", ondelete="SET NULL")
    )
    interview_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("interview_rounds.id", ondelete="SET NULL")
    )
    assessment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("assessments.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(32), default="custom")  # interview|assessment_deadline|application_deadline|prep|follow_up|custom
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    original_timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    location: Mapped[str] = mapped_column(String(255), default="")
    meeting_url: Mapped[str] = mapped_column(String(1024), default="")
    status: Mapped[str] = mapped_column(String(24), default="CONFIRMED")  # PROPOSED|CONFIRMED|CANCELLED
    version: Mapped[int] = mapped_column(Integer, default=1)
    sync_policy: Mapped[str] = mapped_column(String(24), default="manual")  # manual | auto
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CalendarEventBinding(Base):
    __tablename__ = "calendar_event_bindings"
    __table_args__ = (
        UniqueConstraint("career_event_id", "connection_id", name="uq_cal_binding_event_conn"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    career_event_id: Mapped[UUID] = mapped_column(
        ForeignKey("career_events.id", ondelete="CASCADE")
    )
    connection_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_connections.id", ondelete="CASCADE")
    )
    calendar_id: Mapped[str] = mapped_column(String(255), default="primary")
    external_event_id: Mapped[str] = mapped_column(String(512))
    etag_or_change_key: Mapped[str] = mapped_column(String(512), default="")
    synced_version: Mapped[int] = mapped_column(Integer, default=1)
    sync_status: Mapped[str] = mapped_column(String(24), default="synced")  # synced|pending|conflict|failed
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_error: Mapped[str | None] = mapped_column(Text)


class CalendarSyncCursor(Base):
    __tablename__ = "calendar_sync_cursors"
    __table_args__ = (
        UniqueConstraint("connection_id", "calendar_id", name="uq_cal_cursor_conn_cal"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_connections.id", ondelete="CASCADE")
    )
    calendar_id: Mapped[str] = mapped_column(String(255), default="primary")
    cursor_type: Mapped[str] = mapped_column(String(32))  # sync_token | delta_link
    cursor_value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
