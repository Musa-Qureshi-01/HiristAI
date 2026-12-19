"""Add disabled Glassdoor and Bayt boards and persist feed continuation."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0018_jobspy_india_boards"
down_revision = "0017_jobspy_offline_verify"
branch_labels = None
depends_on = None

NEW_BOARDS = ("glassdoor", "bayt")


def upgrade():
    with op.batch_alter_table("jobspy_board_states") as batch:
        batch.drop_constraint("ck_jobspy_board", type_="check")
        batch.create_check_constraint(
            "ck_jobspy_board", "board IN ('naukri', 'indeed', 'linkedin', 'glassdoor', 'bayt')",
        )
    boards = sa.table("jobspy_board_states", sa.column("board", sa.String))
    op.bulk_insert(boards, [{"board": board} for board in NEW_BOARDS])
    op.create_table(
        "jobspy_feed_checkpoints",
        sa.Column("board", sa.String(16), sa.ForeignKey("jobspy_board_states.board"), primary_key=True),
        sa.Column("feed_key", sa.String(64), nullable=False),
        sa.Column("configuration_version", sa.Integer, nullable=False),
        sa.Column("cursor", sa.String(512)),
        sa.Column("recent_cursors", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
    )


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text(
        "SELECT 1 FROM jobspy_pilot_runs WHERE board IN ('glassdoor', 'bayt') LIMIT 1"
    )).first():
        raise RuntimeError("Glassdoor or Bayt run history exists. Disable the boards and retain the schema.")
    op.drop_table("jobspy_feed_checkpoints")
    op.execute("DELETE FROM jobspy_board_states WHERE board IN ('glassdoor', 'bayt')")
    with op.batch_alter_table("jobspy_board_states") as batch:
        batch.drop_constraint("ck_jobspy_board", type_="check")
        batch.create_check_constraint("ck_jobspy_board", "board IN ('naukri', 'indeed', 'linkedin')")
