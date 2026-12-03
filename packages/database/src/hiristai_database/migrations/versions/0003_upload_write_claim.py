"""Protect in-progress uploads while storage I/O runs outside PostgreSQL."""

import sqlalchemy as sa
from alembic import op

revision = "0003_upload_write_claim"
down_revision = "0002_resume_parses"


def upgrade():
    op.add_column("candidate_uploads", sa.Column("write_token", sa.Uuid()))
    op.add_column(
        "candidate_uploads", sa.Column("write_expires_at", sa.DateTime(timezone=True))
    )


def downgrade():
    op.drop_column("candidate_uploads", "write_expires_at")
    op.drop_column("candidate_uploads", "write_token")
