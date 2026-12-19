"""Add verified offline openings, path candidates, and check history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0017_jobspy_offline_verify"
down_revision = "0016_jobspy_offline_pilot"


def upgrade():
    epoch = op.create_table(
        "jobspy_verification_epoch",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
    )
    op.bulk_insert(epoch, [{"id": 1}])
    op.create_table(
        "jobspy_openings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("employer_host", sa.String(255), nullable=False),
        sa.Column("employer_key", sa.String(255), nullable=False),
        sa.Column("title_key", sa.String(512), nullable=False),
        sa.Column("geography", sa.String(255), nullable=False),
        sa.Column("employer_url", sa.String(1024), nullable=False),
        sa.Column("requisition_id", sa.String(255)),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("selected_path_id", sa.Uuid()),
    )
    op.create_index("ix_jobspy_openings_employer_host", "jobspy_openings", ["employer_host"])
    op.create_table(
        "jobspy_apply_paths",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("opening_id", sa.Uuid(), sa.ForeignKey("jobspy_openings.id"), nullable=False),
        sa.Column("observation_id", sa.Uuid(), sa.ForeignKey("jobspy_observations.id"), nullable=False),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("destination_label", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("failures", sa.Integer, nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.UniqueConstraint("observation_id", "url", name="uq_jobspy_observation_path"),
    )
    op.create_table(
        "jobspy_verification_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("opening_id", sa.Uuid(), sa.ForeignKey("jobspy_openings.id")),
        sa.Column("observation_id", sa.Uuid(), sa.ForeignKey("jobspy_observations.id"), nullable=False),
        sa.Column("source_run_id", sa.Uuid(), sa.ForeignKey("jobspy_pilot_runs.id"), nullable=False),
        sa.Column("path_id", sa.Uuid(), sa.ForeignKey("jobspy_apply_paths.id")),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("listing_status", sa.String(24), nullable=False),
        sa.Column("evidence", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    )
    for table in ("jobspy_apply_paths", "jobspy_verification_checks"):
        for column in ("opening_id", "observation_id"):
            op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM jobspy_verification_checks LIMIT 1")):
        raise RuntimeError("JobSpy verification history exists. Retain the schema for rollback.")
    for table in (
        "jobspy_verification_checks", "jobspy_apply_paths", "jobspy_openings",
        "jobspy_verification_epoch",
    ):
        op.drop_table(table)
