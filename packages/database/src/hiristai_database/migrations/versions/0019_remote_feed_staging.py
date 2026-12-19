"""Add disabled remote-feed sources and isolated page staging."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0019_remote_feed_staging"
down_revision = "0018_jobspy_india_boards"
branch_labels = None
depends_on = None

SOURCES = (
    ("himalayas", "https://himalayas.app/jobs/api", 60, "https://himalayas.app/terms",
     "preserve_supplied_application_link"),
    ("jobicy", "https://jobicy.com/api/jobs", 60, "https://github.com/Jobicy/remote-jobs-api",
     "preserve_public_listing"),
    ("remoteok", "https://remoteok.com/api", 360, "https://www.remoteok.com/faq",
     "preserve_listing_and_unverified_apply_url"),
    ("weworkremotely", "https://weworkremotely.com/remote-jobs.rss", 360,
     "https://weworkremotely.com/remote-job-rss-feed", "preserve_public_listing"),
)


def upgrade():
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    sources = op.create_table(
        "remote_feed_sources",
        sa.Column("source_id", sa.String(32), primary_key=True),
        sa.Column("endpoint", sa.String(1024), nullable=False),
        sa.Column("permission_metadata", json_type, nullable=False),
        sa.Column("min_poll_minutes", sa.Integer, nullable=False),
        sa.Column("offline_enabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("configuration_version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("active_run_id", sa.Uuid()),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("consecutive_failures", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_outcome", sa.String(24)),
        sa.CheckConstraint(
            "source_id IN ('himalayas', 'jobicy', 'remoteok', 'weworkremotely')",
            name="ck_remote_feed_source_id",
        ),
    )
    op.bulk_insert(sources, [
        {
            "source_id": name, "endpoint": endpoint, "min_poll_minutes": interval,
            "permission_metadata": {
                "reference": reference,
                "reviewed_at": "2026-12-19",
                "status": "documented_public_feed_conditions",
                "approved_use": "offline_fixture_only",
                "live_release_review_required": True,
                "apply_policy": policy,
                "permitted_fixture_fields": [
                    "external_id", "title", "company_name", "source_url", "apply_url",
                    "location_raw", "description_html_or_text", "remote_hint",
                    "employment_type_hint", "salary_min", "salary_max", "salary_currency",
                    "posted_at", "raw_metadata",
                ],
            },
        }
        for name, endpoint, interval, reference, policy in SOURCES
    ])
    op.create_table(
        "remote_feed_checkpoints",
        sa.Column("source_id", sa.String(32), sa.ForeignKey("remote_feed_sources.source_id"), primary_key=True),
        sa.Column("configuration_version", sa.Integer, nullable=False),
        sa.Column("traversal_id", sa.Uuid(), nullable=False),
        sa.Column("cursor", sa.String(2048)),
        sa.Column("pages_committed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "remote_feed_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.String(32), sa.ForeignKey("remote_feed_sources.source_id"), nullable=False),
        sa.Column("configuration_version", sa.Integer, nullable=False),
        sa.Column("traversal_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer, nullable=False),
        sa.Column("input_cursor_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("evidence", json_type),
    )
    op.create_index(
        "ix_remote_feed_runs_cursor", "remote_feed_runs",
        ["source_id", "traversal_id", "input_cursor_hash"],
    )
    op.create_table(
        "remote_feed_observations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.String(32), sa.ForeignKey("remote_feed_sources.source_id"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_id", sa.Uuid(), sa.ForeignKey("remote_feed_runs.id"), nullable=False),
        sa.Column("last_traversal_id", sa.Uuid(), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.UniqueConstraint("source_id", "external_id", name="uq_remote_feed_source_external_id"),
    )


def downgrade():
    connection = op.get_bind()
    for table in ("remote_feed_runs", "remote_feed_observations", "remote_feed_checkpoints"):
        if connection.scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Remote feed staging history exists. Disable offline sources and retain the schema.")
    if connection.scalar(sa.text("SELECT 1 FROM remote_feed_sources WHERE offline_enabled = true LIMIT 1")):
        raise RuntimeError("Disable offline remote feed sources before rolling back the schema.")
    op.drop_table("remote_feed_observations")
    op.drop_table("remote_feed_runs")
    op.drop_table("remote_feed_checkpoints")
    op.drop_table("remote_feed_sources")

