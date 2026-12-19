"""Stage offline JobSpy observations and fenced run history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0016_jobspy_offline_pilot"
down_revision = "0015_company_listing_lifecycle"


def upgrade():
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    boards = op.create_table(
        "jobspy_board_states",
        sa.Column("board", sa.String(16), primary_key=True),
        sa.Column("offline_enabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("configuration_version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("retry_query", sa.String(255)),
        sa.Column("active_run_id", sa.Uuid()),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("board IN ('naukri', 'indeed', 'linkedin')", name="ck_jobspy_board"),
    )
    op.bulk_insert(boards, [{"board": board} for board in ("naukri", "indeed", "linkedin")])
    op.create_table(
        "jobspy_pilot_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("board", sa.String(16), sa.ForeignKey("jobspy_board_states.board"), nullable=False),
        sa.Column("configuration_version", sa.Integer, nullable=False),
        sa.Column("query", sa.String(255), nullable=False),
        sa.Column("attempt", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("evidence", json_type),
    )
    op.create_index("ix_jobspy_pilot_runs_board", "jobspy_pilot_runs", ["board"])
    op.create_table(
        "jobspy_observations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("board", sa.String(16), sa.ForeignKey("jobspy_board_states.board"), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_id", sa.Uuid(), sa.ForeignKey("jobspy_pilot_runs.id"), nullable=False),
        sa.Column("payload", json_type, nullable=False),
        sa.UniqueConstraint("board", "external_id", name="uq_jobspy_board_external_id"),
    )


def downgrade():
    for table in ("jobspy_pilot_runs", "jobspy_observations"):
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("JobSpy history exists. Disable the offline boards and retain the schema.")
    op.drop_table("jobspy_observations")
    op.drop_table("jobspy_pilot_runs")
    op.drop_table("jobspy_board_states")
