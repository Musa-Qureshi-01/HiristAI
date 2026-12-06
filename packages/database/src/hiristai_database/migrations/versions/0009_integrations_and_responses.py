"""Add Integration Hub, Email Intelligence, and Response Correlation tables (TASK-09A)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_integrations_and_responses"
down_revision = "0008_application_automation"

JsonCol = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "integration_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("external_account_id", sa.String(255), nullable=False),
        sa.Column("account_email", sa.String(320), nullable=False),
        sa.Column("scopes_json", JsonCol, nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("health_status", sa.String(32), nullable=False, server_default="healthy"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("profile_id", "provider", "external_account_id", name="uq_integ_conn_account"),
    )
    op.create_index("ix_integ_conn_profile", "integration_connections", ["profile_id"])

    op.create_table(
        "oauth_states",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("state_token", sa.String(128), nullable=False, unique=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("code_verifier", sa.String(256), nullable=False),
        sa.Column("redirect_uri", sa.String(512), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "integration_credentials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("key_version", sa.String(24), nullable=False, server_default="v1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "integration_sync_cursors",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("cursor_type", sa.String(32), nullable=False),
        sa.Column("cursor_value", sa.Text(), nullable=False, server_default=""),
        sa.Column("lookback_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "integration_sync_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="running"),
        sa.Column("messages_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("messages_ingested", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("responses_classified", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_sync_runs_conn", "integration_sync_runs", ["connection_id"])

    op.create_table(
        "recruitment_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_message_id", sa.String(255), nullable=False),
        sa.Column("thread_id", sa.String(255), nullable=False, server_default=""),
        sa.Column("sender_email", sa.String(320), nullable=False, server_default=""),
        sa.Column("sender_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("sender_domain", sa.String(255), nullable=False, server_default=""),
        sa.Column("subject", sa.String(512), nullable=False, server_default=""),
        sa.Column("snippet", sa.Text(), nullable=False, server_default=""),
        sa.Column("sanitized_html", sa.Text(), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("extracted_links_json", JsonCol, nullable=False),
        sa.Column("source_web_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("connection_id", "provider_message_id", name="uq_recruit_msg_dedup"),
    )
    op.create_index("ix_recruit_msg_profile_recv", "recruitment_messages", ["profile_id", "received_at"])

    op.create_table(
        "response_classifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("recruitment_messages.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("classifier_version", sa.String(32), nullable=False, server_default="det-v1"),
        sa.Column("classification_source", sa.String(24), nullable=False, server_default="deterministic"),
        sa.Column("employer_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("job_title", sa.String(255), nullable=False, server_default=""),
        sa.Column("requisition_id", sa.String(128), nullable=False, server_default=""),
        sa.Column("confirmation_id", sa.String(128), nullable=False, server_default=""),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("interview_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("interview_timezone", sa.String(64), nullable=False, server_default=""),
        sa.Column("meeting_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("requested_action", sa.String(512), nullable=False, server_default=""),
        sa.Column("evidence_refs_json", JsonCol, nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resp_cls_profile_review", "response_classifications", ["profile_id", "needs_review"])

    op.create_table(
        "response_application_links",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("classification_id", sa.Uuid(), sa.ForeignKey("response_classifications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("link_source", sa.String(24), nullable=False, server_default="deterministic"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("notes", sa.String(512), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resp_app_links_cls", "response_application_links", ["classification_id"])


def downgrade():
    op.drop_table("response_application_links")
    op.drop_table("response_classifications")
    op.drop_table("recruitment_messages")
    op.drop_table("integration_sync_runs")
    op.drop_table("integration_sync_cursors")
    op.drop_table("integration_credentials")
    op.drop_table("oauth_states")
    op.drop_table("integration_connections")

