"""SQLAlchemy ORM models for Notification Engine, Scheduling, Job Alerts & Follow-ups (TASK-09C)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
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

JsonCol = JSON().with_variant(JSONB(), "postgresql")


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("profile_id", "dedup_key", name="uq_notifications_profile_dedup"),
        Index("ix_notifications_inbox", "profile_id", "archived_at", "created_at"),
        Index("ix_notifications_unread", "profile_id", "read_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(48), index=True)
    priority: Mapped[str] = mapped_column(String(24), default="normal")  # low | normal | high | urgent
    title: Mapped[str] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(Text)
    entity_type: Mapped[str] = mapped_column(String(64), default="")
    entity_id: Mapped[str] = mapped_column(String(128), default="")
    action_url: Mapped[str] = mapped_column(String(512), default="")
    event_source: Mapped[str] = mapped_column(String(96), default="")
    dedup_key: Mapped[str] = mapped_column(String(255))
    metadata_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        Index("ix_notif_deliveries_retry", "status", "next_attempt_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    notification_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    channel: Mapped[str] = mapped_column(String(24))  # in_app | email
    status: Mapped[str] = mapped_column(
        String(32), default="PENDING"
    )  # PENDING|SCHEDULED|PROCESSING|DELIVERED|RETRY_PENDING|FAILED|SUPPRESSED|CANCELLED|DELIVERY_UNCERTAIN
    provider: Mapped[str] = mapped_column(String(48), default="in_app")
    provider_message_id: Mapped[str] = mapped_column(String(255), default="")
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str] = mapped_column(Text, default="")
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    quiet_hours_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    quiet_start_local: Mapped[str] = mapped_column(String(8), default="22:00")
    quiet_end_local: Mapped[str] = mapped_column(String(8), default="08:00")
    quiet_hours_policy: Mapped[str] = mapped_column(String(32), default="defer_optional")  # defer_optional | allow_urgent
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    digest_frequency: Mapped[str] = mapped_column(String(24), default="daily")  # none | daily | weekly
    category_settings_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    reminder_intervals_json: Mapped[list] = mapped_column(JsonCol, default=lambda: [1440, 120])
    default_followup_days: Mapped[int] = mapped_column(Integer, default=7)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class NotificationSchedule(Base):
    __tablename__ = "notification_schedules"
    __table_args__ = (
        Index("ix_notif_schedules_due", "status", "due_at"),
        Index("ix_notif_schedules_entity", "entity_type", "entity_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    schedule_type: Mapped[str] = mapped_column(String(48))  # interview_reminder|assessment_reminder|custom_reminder|followup_due|digest
    entity_type: Mapped[str] = mapped_column(String(48), default="custom")
    entity_id: Mapped[str] = mapped_column(String(128), default="")
    entity_version: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(255), default="")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(24), default="PENDING")  # PENDING|CLAIMED|DELIVERED|CANCELLED|FAILED
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    payload_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationConsumerReceipt(Base):
    __tablename__ = "notification_consumer_receipts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_id: Mapped[str] = mapped_column(String(255), unique=True)
    event_type: Mapped[str] = mapped_column(String(96), index=True)
    profile_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JobAlertRule(Base):
    __tablename__ = "job_alert_rules"
    __table_args__ = (Index("ix_job_alerts_active_freq", "is_active", "frequency"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    mode: Mapped[str] = mapped_column(String(24), default="intelligent")  # search | intelligent
    frequency: Mapped[str] = mapped_column(String(24), default="immediate")  # immediate | daily | weekly | paused
    filters_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    min_match_score: Mapped[float] = mapped_column(Float, default=0.0)
    include_unknown_compensation: Mapped[bool] = mapped_column(Boolean, default=True)
    max_posting_age_days: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class JobAlertMatch(Base):
    __tablename__ = "job_alert_matches"
    __table_args__ = (
        UniqueConstraint("alert_rule_id", "job_id", name="uq_job_alert_match_rule_job"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    alert_rule_id: Mapped[UUID] = mapped_column(
        ForeignKey("job_alert_rules.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    match_score: Mapped[float | None] = mapped_column(Float)
    match_reasons_json: Mapped[list] = mapped_column(JsonCol, default=list)
    notification_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("notifications.id", ondelete="SET NULL")
    )
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FollowupSchedule(Base):
    __tablename__ = "followup_schedules"
    __table_args__ = (
        UniqueConstraint("tracking_id", name="uq_followup_tracking"),
        Index("ix_followup_profile_status_due", "profile_id", "status", "due_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    tracking_id: Mapped[UUID] = mapped_column(
        ForeignKey("application_tracking_records.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(24), default="upcoming"
    )  # due | upcoming | snoozed | completed | dismissed | suppressed
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class FollowupDraft(Base):
    __tablename__ = "followup_drafts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    followup_id: Mapped[UUID] = mapped_column(
        ForeignKey("followup_schedules.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(String(255))
    body_text: Mapped[str] = mapped_column(Text)
    grounding_facts_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    model_used: Mapped[str] = mapped_column(String(96), default="deterministic-fallback")
    cost_usd: Mapped[float | None] = mapped_column(Float)
    edited_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    copied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DigestRun(Base):
    __tablename__ = "digest_runs"
    __table_args__ = (
        UniqueConstraint("profile_id", "frequency", "window_end", name="uq_digest_run_window"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    frequency: Mapped[str] = mapped_column(String(24))  # daily | weekly
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary_json: Mapped[dict] = mapped_column(JsonCol, default=dict)
    status: Mapped[str] = mapped_column(String(24), default="generated")  # generated | delivered | failed | skipped
    delivery_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("notification_deliveries.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
