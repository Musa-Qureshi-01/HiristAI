"""Add Notification Engine, Scheduling, Job Alerts, and Follow-up tables (TASK-09C)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011_notifications_alerts"
down_revision = "0010_tracking_calendar"


def upgrade():
    jsonb = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("priority", sa.String(24), nullable=False, server_default="normal"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False, server_default=""),
        sa.Column("entity_id", sa.String(128), nullable=False, server_default=""),
        sa.Column("action_url", sa.String(512), nullable=False, server_default=""),
        sa.Column("event_source", sa.String(96), nullable=False, server_default=""),
        sa.Column("dedup_key", sa.String(255), nullable=False),
        sa.Column("metadata_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("profile_id", "dedup_key", name="uq_notifications_profile_dedup"),
    )
    op.create_index("ix_notifications_profile_id", "notifications", ["profile_id"])
    op.create_index("ix_notifications_category", "notifications", ["category"])
    op.create_index("ix_notifications_inbox", "notifications", ["profile_id", "archived_at", "created_at"])
    op.create_index("ix_notifications_unread", "notifications", ["profile_id", "read_at"])

    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("notification_id", sa.Uuid(), sa.ForeignKey("notifications.id", ondelete="CASCADE"), nullable=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("provider", sa.String(48), nullable=False, server_default="in_app"),
        sa.Column("provider_message_id", sa.String(255), nullable=False, server_default=""),
        sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_notification_deliveries_notification_id", "notification_deliveries", ["notification_id"])
    op.create_index("ix_notification_deliveries_profile_id", "notification_deliveries", ["profile_id"])
    op.create_index("ix_notif_deliveries_retry", "notification_deliveries", ["status", "next_attempt_at"])

    op.create_table(
        "notification_preferences",
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("quiet_hours_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("quiet_start_local", sa.String(8), nullable=False, server_default="22:00"),
        sa.Column("quiet_end_local", sa.String(8), nullable=False, server_default="08:00"),
        sa.Column("quiet_hours_policy", sa.String(32), nullable=False, server_default="defer_optional"),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("digest_frequency", sa.String(24), nullable=False, server_default="daily"),
        sa.Column("category_settings_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("reminder_intervals_json", jsonb, nullable=False, server_default="[1440, 120]"),
        sa.Column("default_followup_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "notification_schedules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("schedule_type", sa.String(48), nullable=False),
        sa.Column("entity_type", sa.String(48), nullable=False, server_default="custom"),
        sa.Column("entity_id", sa.String(128), nullable=False, server_default=""),
        sa.Column("entity_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title", sa.String(255), nullable=False, server_default=""),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
        sa.Column("payload_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_notification_schedules_profile_id", "notification_schedules", ["profile_id"])
    op.create_index("ix_notif_schedules_due", "notification_schedules", ["status", "due_at"])
    op.create_index("ix_notif_schedules_entity", "notification_schedules", ["entity_type", "entity_id", "status"])

    op.create_table(
        "notification_consumer_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("event_id", sa.String(255), nullable=False, unique=True),
        sa.Column("event_type", sa.String(96), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_notification_consumer_receipts_event_type", "notification_consumer_receipts", ["event_type"])
    op.create_index("ix_notification_consumer_receipts_profile_id", "notification_consumer_receipts", ["profile_id"])

    op.create_table(
        "job_alert_rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("mode", sa.String(24), nullable=False, server_default="intelligent"),
        sa.Column("frequency", sa.String(24), nullable=False, server_default="immediate"),
        sa.Column("filters_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("min_match_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("include_unknown_compensation", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("max_posting_age_days", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_job_alert_rules_profile_id", "job_alert_rules", ["profile_id"])
    op.create_index("ix_job_alerts_active_freq", "job_alert_rules", ["is_active", "frequency"])

    op.create_table(
        "job_alert_matches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("alert_rule_id", sa.Uuid(), sa.ForeignKey("job_alert_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("match_score", sa.Float(), nullable=True),
        sa.Column("match_reasons_json", jsonb, nullable=False, server_default="[]"),
        sa.Column("notification_id", sa.Uuid(), sa.ForeignKey("notifications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("alert_rule_id", "job_id", name="uq_job_alert_match_rule_job"),
    )
    op.create_index("ix_job_alert_matches_alert_rule_id", "job_alert_matches", ["alert_rule_id"])
    op.create_index("ix_job_alert_matches_job_id", "job_alert_matches", ["job_id"])
    op.create_index("ix_job_alert_matches_profile_id", "job_alert_matches", ["profile_id"])

    op.create_table(
        "followup_schedules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("application_tracking_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="upcoming"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tracking_id", name="uq_followup_tracking"),
    )
    op.create_index("ix_followup_schedules_profile_id", "followup_schedules", ["profile_id"])
    op.create_index("ix_followup_profile_status_due", "followup_schedules", ["profile_id", "status", "due_at"])

    op.create_table(
        "followup_drafts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("followup_id", sa.Uuid(), sa.ForeignKey("followup_schedules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("grounding_facts_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("model_used", sa.String(96), nullable=False, server_default="deterministic-fallback"),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("edited_by_user", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_followup_drafts_followup_id", "followup_drafts", ["followup_id"])
    op.create_index("ix_followup_drafts_profile_id", "followup_drafts", ["profile_id"])

    op.create_table(
        "digest_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("frequency", sa.String(24), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("status", sa.String(24), nullable=False, server_default="generated"),
        sa.Column("delivery_id", sa.Uuid(), sa.ForeignKey("notification_deliveries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("profile_id", "frequency", "window_end", name="uq_digest_run_window"),
    )
    op.create_index("ix_digest_runs_profile_id", "digest_runs", ["profile_id"])


def downgrade():
    for tbl in [
        "digest_runs",
        "followup_drafts",
        "followup_schedules",
        "job_alert_matches",
        "job_alert_rules",
        "notification_consumer_receipts",
        "notification_schedules",
        "notification_preferences",
        "notification_deliveries",
        "notifications",
    ]:
        op.drop_table(tbl)
