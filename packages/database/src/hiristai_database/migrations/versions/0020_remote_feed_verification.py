"""Add isolated remote-feed opening identity and verification evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0020_remote_feed_verification"
down_revision = "0019_remote_feed_staging"
branch_labels = None
depends_on = None


def upgrade():
    epoch = op.create_table(
        "remote_feed_verification_epoch",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
    )
    op.bulk_insert(epoch, [{"id": 1}])
    op.create_table(
        "remote_feed_openings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("employer_host", sa.String(255), nullable=False),
        sa.Column("employer_key", sa.String(255), nullable=False),
        sa.Column("title_key", sa.String(512), nullable=False),
        sa.Column("geography_key", sa.String(80), nullable=False),
        sa.Column("employer_url", sa.String(1024), nullable=False),
        sa.Column("requisition_id", sa.String(255)),
    )
    op.create_index("ix_remote_feed_openings_requisition", "remote_feed_openings", ["employer_host", "requisition_id"])
    op.create_index("ix_remote_feed_openings_url", "remote_feed_openings", ["employer_host", "employer_url"])
    op.create_table(
        "remote_feed_verification_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("observation_id", sa.Uuid(), sa.ForeignKey("remote_feed_observations.id"), nullable=False),
        sa.Column("source_run_id", sa.Uuid(), sa.ForeignKey("remote_feed_runs.id"), nullable=False),
        sa.Column("configuration_version", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False, unique=True),
        sa.Column("opening_id", sa.Uuid(), sa.ForeignKey("remote_feed_openings.id")),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("employer_key", sa.String(255), nullable=False),
        sa.Column("title_key", sa.String(512), nullable=False),
        sa.Column("listing_status", sa.String(24), nullable=False),
        sa.Column("application_status", sa.String(24), nullable=False),
        sa.Column("india_eligibility", sa.String(16), nullable=False),
        sa.Column("role_category", sa.String(16), nullable=False),
        sa.Column("employer_url", sa.String(1024)),
        sa.Column("employer_requisition_id", sa.String(255)),
        sa.Column("candidate_url", sa.String(1024)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("evidence", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    )
    op.create_index(
        "ix_remote_feed_checks_observation_revision", "remote_feed_verification_checks", ["observation_id", "revision"],
    )
    op.create_index("ix_remote_feed_checks_opening", "remote_feed_verification_checks", ["opening_id"])
    op.create_index("ix_remote_feed_checks_employer", "remote_feed_verification_checks", ["employer_key"])


def downgrade():
    db = op.get_bind()
    for table in ("remote_feed_verification_checks", "remote_feed_openings"):
        if db.scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Remote feed verification history exists. Retain staged evidence for rollback.")
    op.drop_table("remote_feed_verification_checks")
    op.drop_table("remote_feed_openings")
    op.drop_table("remote_feed_verification_epoch")

