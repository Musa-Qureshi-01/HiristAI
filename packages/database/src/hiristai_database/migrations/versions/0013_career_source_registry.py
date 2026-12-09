"""Add company career source identity and validation evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0013_career_source_registry"
down_revision = "0012_company_directory"


def upgrade():
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    op.add_column("companies", sa.Column("registry_domain_key", sa.String(255)))
    op.add_column("companies", sa.Column("career_validation", json_type))
    op.create_index("uq_companies_registry_domain_key", "companies", ["registry_domain_key"], unique=True)
    op.add_column("job_sources", sa.Column("source_kind", sa.String(24), nullable=False, server_default="general"))
    op.add_column("job_sources", sa.Column("validation_state", sa.String(24), nullable=False, server_default="pending"))
    op.add_column("job_sources", sa.Column("official_domain_evidence", json_type))
    op.add_column("job_sources", sa.Column("permission_metadata", json_type))
    op.add_column("job_sources", sa.Column("configuration_version", sa.Integer(), nullable=False, server_default="0"))
    career = sa.text("source_kind = 'company_career'")
    op.create_index(
        "uq_job_sources_career_company", "job_sources", ["company_id"], unique=True,
        postgresql_where=career, sqlite_where=career,
    )
    op.create_index(
        "uq_job_sources_career_board", "job_sources", ["provider_type", sa.text("lower(board_token_or_url)")],
        unique=True, postgresql_where=career, sqlite_where=career,
    )


def downgrade():
    # An old reader would treat these rows as general sources. Keep the registry
    # and collection guards in place once a career source has been recorded.
    bind = op.get_bind()
    if bind.scalar(sa.text("SELECT 1 FROM job_sources WHERE source_kind = 'company_career' LIMIT 1")) or bind.scalar(
        sa.text("SELECT 1 FROM companies WHERE registry_domain_key IS NOT NULL OR career_validation IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError("Registry data exists. Keep the registry migration and use forward recovery.")
    op.drop_index("uq_job_sources_career_board", table_name="job_sources")
    op.drop_index("uq_job_sources_career_company", table_name="job_sources")
    for column in ("configuration_version", "permission_metadata", "official_domain_evidence", "validation_state", "source_kind"):
        op.drop_column("job_sources", column)
    op.drop_index("uq_companies_registry_domain_key", table_name="companies")
    op.drop_column("companies", "career_validation")
    op.drop_column("companies", "registry_domain_key")
