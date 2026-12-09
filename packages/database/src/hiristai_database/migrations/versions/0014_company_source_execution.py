"""Add durable company source due times and execution leases."""

import sqlalchemy as sa
from alembic import op

revision = "0014_company_source_execution"
down_revision = "0013_career_source_registry"


def upgrade():
    op.create_table(
        "company_source_executions",
        sa.Column("source_id", sa.Uuid(), sa.ForeignKey("job_sources.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("next_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("claim_run_id", sa.Uuid(), sa.ForeignKey("discovery_runs.id", ondelete="SET NULL")),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("configuration_version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_company_source_executions_next_due_at", "company_source_executions", ["next_due_at"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM company_source_executions LIMIT 1")):
        raise RuntimeError("Company execution history exists. Disable dispatch and use forward recovery.")
    op.drop_table("company_source_executions")
