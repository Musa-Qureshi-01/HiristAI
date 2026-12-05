"""Add job discovery, intelligence, verification, and transactional outbox tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_jobs_discovery_intelligence"
down_revision = "0003_upload_write_claim"

JsonCol = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "companies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False, unique=True),
        sa.Column("domain", sa.String(255)),
        sa.Column("careers_url", sa.String(1024)),
        sa.Column("region", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_companies_normalized_name", "companies", ["normalized_name"])

    op.create_table(
        "job_sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("provider_type", sa.String(32), nullable=False),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("board_token_or_url", sa.String(1024), nullable=False),
        sa.Column("region", sa.String(64), nullable=False, server_default="global"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("rate_limit_rpm", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("config", JsonCol),
        sa.Column("health_status", sa.String(24), nullable=False, server_default="healthy"),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("circuit_open_until", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_job_sources_provider_type", "job_sources", ["provider_type"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("normalized_title", sa.String(512), nullable=False),
        sa.Column("canonical_url", sa.String(1024), nullable=False, unique=True),
        sa.Column("apply_url", sa.String(1024)),
        sa.Column("location_raw", sa.String(255)),
        sa.Column("country", sa.String(64)),
        sa.Column("region", sa.String(64), nullable=False, server_default="unknown"),
        sa.Column("remote_type", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("employment_type", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("seniority", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("salary_min", sa.Integer()),
        sa.Column("salary_max", sa.Integer()),
        sa.Column("salary_currency", sa.String(8)),
        sa.Column("description_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("verification_status", sa.String(24), nullable=False, server_default="unverified"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True)),
        sa.Column("ghost_risk_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("ghost_risk_signals", JsonCol, nullable=False),
        sa.Column("skills", JsonCol, nullable=False),
        sa.Column("experience_min_years", sa.Float()),
        sa.Column("qualifications", JsonCol, nullable=False),
        sa.Column("intelligence", JsonCol),
        sa.Column("enrichment_content_hash", sa.String(64)),
        sa.Column("enrichment_prompt_version", sa.String(32)),
        sa.Column("embedding", JsonCol),
    )
    op.create_index("ix_jobs_company_name", "jobs", ["company_name"])
    op.create_index("ix_jobs_normalized_title", "jobs", ["normalized_title"])
    op.create_index("ix_jobs_country", "jobs", ["country"])
    op.create_index("ix_jobs_content_hash", "jobs", ["content_hash"])
    op.create_index("ix_jobs_fingerprint", "jobs", ["fingerprint"])
    op.create_index("ix_jobs_status_last_seen", "jobs", ["status", "last_seen_at"])
    op.create_index("ix_jobs_region_remote_status", "jobs", ["region", "remote_type", "status"])

    op.create_table(
        "job_source_mappings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "source_id", sa.Uuid(), sa.ForeignKey("job_sources.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("source_url", sa.String(1024), nullable=False),
        sa.Column("raw_hash", sa.String(64), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("source_id", "external_id", name="uq_source_external_id"),
    )
    op.create_index("ix_job_source_mappings_job_id", "job_source_mappings", ["job_id"])
    op.create_index("ix_job_source_mappings_source_id", "job_source_mappings", ["source_id"])

    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "source_id", sa.Uuid(), sa.ForeignKey("job_sources.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("jobs_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_deduped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Float()),
        sa.Column("error_message", sa.Text()),
    )
    op.create_index("ix_discovery_runs_source_id", "discovery_runs", ["source_id"])

    op.create_table(
        "job_verification_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("http_status", sa.Integer()),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text()),
    )
    op.create_index("ix_job_verification_logs_job_id", "job_verification_logs", ["job_id"])

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("aggregate_type", sa.String(32), nullable=False),
        sa.Column("aggregate_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload", JsonCol, nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("claim_token", sa.Uuid()),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_outbox_events_event_type", "outbox_events", ["event_type"])
    op.create_index("ix_outbox_status_next_attempt", "outbox_events", ["status", "next_attempt_at"])


def downgrade():
    op.drop_table("outbox_events")
    op.drop_table("job_verification_logs")
    op.drop_table("discovery_runs")
    op.drop_table("job_source_mappings")
    op.drop_table("jobs")
    op.drop_table("job_sources")
    op.drop_table("companies")
