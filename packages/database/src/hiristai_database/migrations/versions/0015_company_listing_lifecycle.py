"""Add company posting evidence and source mapping presence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0015_company_listing_lifecycle"
down_revision = "0014_company_source_execution"


def upgrade():
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    op.add_column("job_sources", sa.Column("absence_threshold", sa.Integer(), nullable=False, server_default="3"))
    op.add_column("jobs", sa.Column("career_category", sa.String(16)))
    op.add_column("jobs", sa.Column("india_eligibility", sa.String(16), nullable=False, server_default="unknown"))
    op.add_column("job_source_mappings", sa.Column("presence_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("job_source_mappings", sa.Column("consecutive_absences", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("job_source_mappings", sa.Column("last_absence_run_id", sa.Uuid()))
    op.add_column("job_source_mappings", sa.Column("recruitment_evidence", json_type))
    op.add_column("discovery_runs", sa.Column("extraction_evidence", json_type))


def downgrade():
    changed_data = sa.text("""
        SELECT 1 FROM discovery_runs WHERE extraction_evidence IS NOT NULL
        UNION ALL
        SELECT 1 FROM jobs WHERE career_category IS NOT NULL OR india_eligibility <> 'unknown'
        UNION ALL
        SELECT 1 FROM job_source_mappings WHERE NOT presence_active OR consecutive_absences <> 0
            OR last_absence_run_id IS NOT NULL OR recruitment_evidence IS NOT NULL
        UNION ALL
        SELECT 1 FROM job_sources WHERE absence_threshold <> 3
        LIMIT 1
    """)
    if op.get_bind().scalar(changed_data):
        raise RuntimeError("Company lifecycle evidence exists. Disable company collection and use forward recovery.")
    op.drop_column("discovery_runs", "extraction_evidence")
    for name in ("recruitment_evidence", "last_absence_run_id", "consecutive_absences", "presence_active"):
        op.drop_column("job_source_mappings", name)
    op.drop_column("jobs", "india_eligibility")
    op.drop_column("jobs", "career_category")
    op.drop_column("job_sources", "absence_threshold")
