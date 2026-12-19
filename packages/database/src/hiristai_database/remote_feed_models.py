"""Isolated observations and durable traversal state for remote feeds."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base
from .job_models import JsonCol


class RemoteFeedSource(Base):
    __tablename__ = "remote_feed_sources"
    __table_args__ = (
        CheckConstraint(
            "source_id IN ('himalayas', 'jobicy', 'remoteok', 'weworkremotely')",
            name="ck_remote_feed_source_id",
        ),
    )

    source_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(1024))
    permission_metadata: Mapped[dict] = mapped_column(JsonCol)
    min_poll_minutes: Mapped[int]
    offline_enabled: Mapped[bool] = mapped_column(server_default=false())
    configuration_version: Mapped[int] = mapped_column(server_default="0")
    active_run_id: Mapped[UUID | None]
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_outcome: Mapped[str | None] = mapped_column(String(24))


class RemoteFeedCheckpoint(Base):
    __tablename__ = "remote_feed_checkpoints"

    source_id: Mapped[str] = mapped_column(ForeignKey("remote_feed_sources.source_id"), primary_key=True)
    configuration_version: Mapped[int]
    traversal_id: Mapped[UUID]
    cursor: Mapped[str | None] = mapped_column(String(2048))
    pages_committed: Mapped[int] = mapped_column(server_default="0")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RemoteFeedIndiaCheckpoint(Base):
    """Independent pagination state for filtered India discovery."""

    __tablename__ = "remote_feed_india_checkpoints"
    __table_args__ = (CheckConstraint("source_id IN ('himalayas', 'jobicy')", name="ck_remote_india_source"),)

    source_id: Mapped[str] = mapped_column(ForeignKey("remote_feed_sources.source_id"), primary_key=True)
    configuration_version: Mapped[int]
    traversal_id: Mapped[UUID]
    cursor: Mapped[str | None] = mapped_column(String(2048))
    pages_committed: Mapped[int] = mapped_column(server_default="0")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RemoteFeedRun(Base):
    """One leased page attempt, including cancelled and incomplete attempts."""

    __tablename__ = "remote_feed_runs"
    __table_args__ = (
        Index("ix_remote_feed_runs_cursor", "source_id", "traversal_id", "input_cursor_hash"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("remote_feed_sources.source_id"))
    configuration_version: Mapped[int]
    traversal_id: Mapped[UUID]
    page_number: Mapped[int]
    input_cursor_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[dict | None] = mapped_column(JsonCol)


class RemoteFeedObservation(Base):
    __tablename__ = "remote_feed_observations"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_remote_feed_source_external_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[str] = mapped_column(ForeignKey("remote_feed_sources.source_id"))
    external_id: Mapped[str] = mapped_column(String(255))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_run_id: Mapped[UUID] = mapped_column(ForeignKey("remote_feed_runs.id"))
    last_traversal_id: Mapped[UUID]
    payload: Mapped[dict] = mapped_column(JsonCol)


class RemoteFeedVerificationEpoch(Base):
    """Serialize opening identity decisions across all staged sources."""

    __tablename__ = "remote_feed_verification_epoch"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    revision: Mapped[int] = mapped_column(server_default="0")


class RemoteFeedOpening(Base):
    """A proven employer opening confined to remote-feed staging."""

    __tablename__ = "remote_feed_openings"
    __table_args__ = (
        Index("ix_remote_feed_openings_requisition", "employer_host", "requisition_id"),
        Index("ix_remote_feed_openings_url", "employer_host", "employer_url"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    employer_host: Mapped[str] = mapped_column(String(255))
    employer_key: Mapped[str] = mapped_column(String(255))
    title_key: Mapped[str] = mapped_column(String(512))
    geography_key: Mapped[str] = mapped_column(String(80))
    employer_url: Mapped[str] = mapped_column(String(1024))
    requisition_id: Mapped[str | None] = mapped_column(String(255))


class RemoteFeedVerificationCheck(Base):
    """Append-only, configuration- and observation-versioned fixture evidence."""

    __tablename__ = "remote_feed_verification_checks"
    __table_args__ = (
        Index("ix_remote_feed_checks_observation_revision", "observation_id", "revision"),
        Index("ix_remote_feed_checks_opening", "opening_id"),
        Index("ix_remote_feed_checks_employer", "employer_key"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    observation_id: Mapped[UUID] = mapped_column(ForeignKey("remote_feed_observations.id"))
    source_run_id: Mapped[UUID] = mapped_column(ForeignKey("remote_feed_runs.id"))
    configuration_version: Mapped[int]
    revision: Mapped[int] = mapped_column(unique=True)
    opening_id: Mapped[UUID | None] = mapped_column(ForeignKey("remote_feed_openings.id"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    employer_key: Mapped[str] = mapped_column(String(255))
    title_key: Mapped[str] = mapped_column(String(512))
    listing_status: Mapped[str] = mapped_column(String(24))
    application_status: Mapped[str] = mapped_column(String(24))
    india_eligibility: Mapped[str] = mapped_column(String(16))
    role_category: Mapped[str] = mapped_column(String(16))
    employer_url: Mapped[str | None] = mapped_column(String(1024))
    employer_requisition_id: Mapped[str | None] = mapped_column(String(255))
    candidate_url: Mapped[str | None] = mapped_column(String(1024))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[dict] = mapped_column(JsonCol)

