"""Database models for Job Discovery, Intelligence, Verification, and Outbox."""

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
    false,
    func,
    select,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

JsonCol = JSON().with_variant(JSONB(), "postgresql")


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        Index("ix_companies_normalized_name", "normalized_name"),
        Index("uq_companies_registry_domain_key", "registry_domain_key", unique=True),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), unique=True)
    domain: Mapped[str | None] = mapped_column(String(255))
    careers_url: Mapped[str | None] = mapped_column(String(1024))
    region: Mapped[str | None] = mapped_column(String(64))
    sectors: Mapped[list[str]] = mapped_column(JsonCol, default=list, server_default="[]")
    accepts_india_applicants: Mapped[bool] = mapped_column(Boolean, server_default=true())
    relocation_available: Mapped[bool] = mapped_column(Boolean, server_default=false())
    career_source_status: Mapped[str] = mapped_column(String(24), server_default="pending_adapter")
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=true())
    notes: Mapped[str | None] = mapped_column(Text)
    registry_domain_key: Mapped[str | None] = mapped_column(String(255))
    career_validation: Mapped[dict | None] = mapped_column(JsonCol)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class JobSource(Base):
    __tablename__ = "job_sources"
    __table_args__ = (
        Index(
            "uq_job_sources_career_company", "company_id", unique=True,
            postgresql_where=text("source_kind = 'company_career'"),
            sqlite_where=text("source_kind = 'company_career'"),
        ),
        Index(
            "uq_job_sources_career_board", "provider_type", text("lower(board_token_or_url)"),
            unique=True, postgresql_where=text("source_kind = 'company_career'"),
            sqlite_where=text("source_kind = 'company_career'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    provider_type: Mapped[str] = mapped_column(String(32), index=True)
    company_id: Mapped[UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    board_token_or_url: Mapped[str] = mapped_column(String(1024))
    region: Mapped[str] = mapped_column(String(64), default="global")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    rate_limit_rpm: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    config: Mapped[dict | None] = mapped_column(JsonCol)
    source_kind: Mapped[str] = mapped_column(String(24), server_default="general")
    validation_state: Mapped[str] = mapped_column(String(24), server_default="pending")
    official_domain_evidence: Mapped[dict | None] = mapped_column(JsonCol)
    permission_metadata: Mapped[dict | None] = mapped_column(JsonCol)
    configuration_version: Mapped[int] = mapped_column(Integer, server_default="0")
    absence_threshold: Mapped[int] = mapped_column(Integer, server_default="3")

    health_status: Mapped[str] = mapped_column(String(24), default="healthy", server_default="healthy")
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    circuit_open_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_status_last_seen", "status", "last_seen_at"),
        Index("ix_jobs_region_remote_status", "region", "remote_type", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    company_id: Mapped[UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    company_name: Mapped[str] = mapped_column(String(255), index=True)
    title: Mapped[str] = mapped_column(String(512))
    normalized_title: Mapped[str] = mapped_column(String(512), index=True)
    canonical_url: Mapped[str] = mapped_column(String(1024), unique=True)
    apply_url: Mapped[str | None] = mapped_column(String(1024))

    location_raw: Mapped[str | None] = mapped_column(String(255))
    country: Mapped[str | None] = mapped_column(String(64), index=True)
    region: Mapped[str] = mapped_column(String(64), default="unknown", server_default="unknown")
    remote_type: Mapped[str] = mapped_column(String(24), default="unknown", server_default="unknown")
    employment_type: Mapped[str] = mapped_column(String(32), default="unknown", server_default="unknown")
    seniority: Mapped[str] = mapped_column(String(24), default="unknown", server_default="unknown")

    salary_min: Mapped[int | None] = mapped_column(Integer)
    salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_currency: Mapped[str | None] = mapped_column(String(8))

    description_text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)

    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())

    status: Mapped[str] = mapped_column(String(24), default="active", server_default="active")
    verification_status: Mapped[str] = mapped_column(
        String(24), default="unverified", server_default="unverified"
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    career_category: Mapped[str | None] = mapped_column(String(16))
    india_eligibility: Mapped[str] = mapped_column(String(16), server_default="unknown")

    ghost_risk_score: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    ghost_risk_signals: Mapped[list] = mapped_column(JsonCol, default=list)

    skills: Mapped[list] = mapped_column(JsonCol, default=list)
    experience_min_years: Mapped[float | None] = mapped_column(Float)
    qualifications: Mapped[list] = mapped_column(JsonCol, default=list)
    intelligence: Mapped[dict | None] = mapped_column(JsonCol)
    enrichment_content_hash: Mapped[str | None] = mapped_column(String(64))
    enrichment_prompt_version: Mapped[str | None] = mapped_column(String(32))
    embedding: Mapped[list | None] = mapped_column(JsonCol)


def metadata_only_job():
    """Identify listings whose company only permits job metadata to be used."""
    return select(Company.id).where(
        Company.id == Job.company_id,
        Company.career_validation["metadata_only"].as_boolean().is_(True),
    ).correlate(Job).exists()


class JobSourceMapping(Base):
    __tablename__ = "job_source_mappings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_source_external_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("job_sources.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(String(1024))
    raw_hash: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    presence_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    consecutive_absences: Mapped[int] = mapped_column(Integer, server_default="0")
    last_absence_run_id: Mapped[UUID | None]
    recruitment_evidence: Mapped[dict | None] = mapped_column(JsonCol)


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("job_sources.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(24), default="running")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    jobs_fetched: Mapped[int] = mapped_column(Integer, default=0)
    jobs_created: Mapped[int] = mapped_column(Integer, default=0)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0)
    jobs_deduped: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    error_message: Mapped[str | None] = mapped_column(Text)
    extraction_evidence: Mapped[dict | None] = mapped_column(JsonCol)


class CompanySourceExecution(Base):
    """One durable scheduling and lease row per company career source."""

    __tablename__ = "company_source_executions"

    source_id: Mapped[UUID] = mapped_column(ForeignKey("job_sources.id", ondelete="CASCADE"), primary_key=True)
    next_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    fence: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    claim_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("discovery_runs.id", ondelete="SET NULL"))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    configuration_version: Mapped[int] = mapped_column(Integer)


class JobVerificationLog(Base):
    __tablename__ = "job_verification_logs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    http_status: Mapped[int | None] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(Text)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        Index("ix_outbox_status_next_attempt", "status", "next_attempt_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    aggregate_type: Mapped[str] = mapped_column(String(32))
    aggregate_id: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JsonCol)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    claim_token: Mapped[UUID | None]
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
