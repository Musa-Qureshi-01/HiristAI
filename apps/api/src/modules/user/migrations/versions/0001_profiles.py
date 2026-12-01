"""Candidate identity, preferences and private upload references."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_profiles"
down_revision = None


def upgrade():
    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("clerk_id", sa.String, nullable=False, unique=True),
        sa.Column("preferences", JSONB),
        sa.Column("resume_id", sa.Uuid),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("email", sa.String),
        sa.Column("event_time", sa.BigInteger, nullable=False),
        sa.Column("event_id", sa.String, nullable=False),
        sa.Column("deleted", sa.Boolean, nullable=False),
    )
    op.create_table(
        "candidate_uploads",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid,
            sa.ForeignKey("candidate_profiles.id"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("digest", sa.String, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_candidate_uploads_profile_id", "candidate_uploads", ["profile_id"]
    )
    op.create_index(
        "ix_candidate_uploads_created_at", "candidate_uploads", ["created_at"]
    )
    op.create_foreign_key(
        "fk_current_resume",
        "candidate_profiles",
        "candidate_uploads",
        ["resume_id"],
        ["id"],
    )


def downgrade():
    op.drop_constraint("fk_current_resume", "candidate_profiles")
    op.drop_table("candidate_uploads")
    op.drop_table("candidate_profiles")
