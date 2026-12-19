"""Add independent India search pagination checkpoints."""

import sqlalchemy as sa
from alembic import op

revision = "0021_remote_feed_india"
down_revision = "0020_remote_feed_verification"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "remote_feed_india_checkpoints",
        sa.Column("source_id", sa.String(32), sa.ForeignKey("remote_feed_sources.source_id"), primary_key=True),
        sa.Column("configuration_version", sa.Integer, nullable=False),
        sa.Column("traversal_id", sa.Uuid(), nullable=False),
        sa.Column("cursor", sa.String(2048)),
        sa.Column("pages_committed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("source_id IN ('himalayas', 'jobicy')", name="ck_remote_india_source"),
    )


def downgrade():
    checkpoint = sa.table("remote_feed_india_checkpoints", sa.column("source_id"))
    if op.get_bind().execute(sa.select(sa.func.count()).select_from(checkpoint)).scalar_one():
        raise RuntimeError("Retain India pagination history before downgrading.")
    op.drop_table("remote_feed_india_checkpoints")
