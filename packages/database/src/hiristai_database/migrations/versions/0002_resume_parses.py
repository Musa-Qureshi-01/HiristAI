"""Persist parsing jobs and results for new resume uploads."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_resume_parses"
down_revision = "0001_profiles"


def upgrade():
    op.create_table(
        "resume_parses",
        sa.Column(
            "upload_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_uploads.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "dispatch_after",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("claim_token", sa.Uuid()),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(32)),
        sa.Column("result", JSONB(none_as_null=True)),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'parsed', 'failed')",
            name="ck_resume_parse_status",
        ),
    )
    op.create_index(
        "ix_resume_parse_status_due", "resume_parses", ["status", "next_attempt_at"]
    )


def downgrade():
    op.drop_table("resume_parses")
