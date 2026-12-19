"""Durable staging records for the offline JobSpy pilot."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base
from .job_models import JsonCol


class JobSpyBoardState(Base):
    __tablename__ = "jobspy_board_states"
    __table_args__ = (
        CheckConstraint(
            "board IN ('naukri', 'indeed', 'linkedin', 'glassdoor', 'bayt')", name="ck_jobspy_board",
        ),
    )

    board: Mapped[str] = mapped_column(String(16), primary_key=True)
    offline_enabled: Mapped[bool] = mapped_column(server_default=false())
    configuration_version: Mapped[int] = mapped_column(server_default="0")
    attempts: Mapped[int] = mapped_column(server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_query: Mapped[str | None] = mapped_column(String(255))
    active_run_id: Mapped[UUID | None]
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobSpyFeedCheckpoint(Base):
    __tablename__ = "jobspy_feed_checkpoints"

    board: Mapped[str] = mapped_column(ForeignKey("jobspy_board_states.board"), primary_key=True)
    feed_key: Mapped[str] = mapped_column(String(64))
    configuration_version: Mapped[int]
    cursor: Mapped[str | None] = mapped_column(String(512))
    recent_cursors: Mapped[list[str]] = mapped_column(JsonCol)


class JobSpyPilotRun(Base):
    __tablename__ = "jobspy_pilot_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    board: Mapped[str] = mapped_column(ForeignKey("jobspy_board_states.board"), index=True)
    configuration_version: Mapped[int]
    query: Mapped[str] = mapped_column(String(255))
    attempt: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[dict | None] = mapped_column(JsonCol)


class JobSpyObservation(Base):
    __tablename__ = "jobspy_observations"
    __table_args__ = (UniqueConstraint("board", "external_id", name="uq_jobspy_board_external_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    board: Mapped[str] = mapped_column(ForeignKey("jobspy_board_states.board"))
    external_id: Mapped[str] = mapped_column(String(255))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_run_id: Mapped[UUID] = mapped_column(ForeignKey("jobspy_pilot_runs.id"))
    payload: Mapped[dict] = mapped_column(JsonCol)


class JobSpyVerificationEpoch(Base):
    __tablename__ = "jobspy_verification_epoch"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    revision: Mapped[int] = mapped_column(server_default="0")


class JobSpyOpening(Base):
    __tablename__ = "jobspy_openings"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    employer_host: Mapped[str] = mapped_column(String(255), index=True)
    employer_key: Mapped[str] = mapped_column(String(255))
    title_key: Mapped[str] = mapped_column(String(512))
    geography: Mapped[str] = mapped_column(String(255))
    employer_url: Mapped[str] = mapped_column(String(1024))
    requisition_id: Mapped[str | None] = mapped_column(String(255))
    revision: Mapped[int]
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    selected_path_id: Mapped[UUID | None]


class JobSpyApplyPath(Base):
    __tablename__ = "jobspy_apply_paths"
    __table_args__ = (
        UniqueConstraint("observation_id", "url", name="uq_jobspy_observation_path"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    opening_id: Mapped[UUID] = mapped_column(ForeignKey("jobspy_openings.id"), index=True)
    observation_id: Mapped[UUID] = mapped_column(ForeignKey("jobspy_observations.id"), index=True)
    url: Mapped[str] = mapped_column(String(1024))
    destination_label: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    failures: Mapped[int]
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(64))


class JobSpyVerificationCheck(Base):
    __tablename__ = "jobspy_verification_checks"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    opening_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobspy_openings.id"), index=True)
    observation_id: Mapped[UUID] = mapped_column(ForeignKey("jobspy_observations.id"), index=True)
    source_run_id: Mapped[UUID] = mapped_column(ForeignKey("jobspy_pilot_runs.id"))
    path_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobspy_apply_paths.id"))
    revision: Mapped[int]
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    listing_status: Mapped[str] = mapped_column(String(24))
    evidence: Mapped[dict] = mapped_column(JsonCol)
