"""Add Application Tracker, Interviews, Assessments, and Career Calendar tables (TASK-09B)."""

import sqlalchemy as sa
from alembic import op

revision = "0010_tracking_calendar"
down_revision = "0009_integrations_and_responses"


def upgrade():
    op.create_table(
        "application_tracking_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, unique=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provenance", sa.String(32), nullable=False, server_default="hirist_submitted"),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("job_title", sa.String(255), nullable=False),
        sa.Column("location", sa.String(255), nullable=False, server_default=""),
        sa.Column("source_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("source_name", sa.String(128), nullable=False, server_default="HiristAI"),
        sa.Column("outcome_stage", sa.String(32), nullable=False, server_default="APPLIED"),
        sa.Column("applied_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("resume_version_id", sa.Uuid(), nullable=True),
        sa.Column("cover_letter_id", sa.Uuid(), nullable=True),
        sa.Column("version_lock", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_uncertain_submission", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_app_tracking_profile_stage", "application_tracking_records", ["profile_id", "outcome_stage"])

    op.create_table(
        "recruitment_outcome_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("application_tracking_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_stage", sa.String(32), nullable=True),
        sa.Column("to_stage", sa.String(32), nullable=False),
        sa.Column("actor_type", sa.String(32), nullable=False, server_default="candidate"),
        sa.Column("source_classification_id", sa.Uuid(), sa.ForeignKey("response_classifications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_outcome_events_tracking", "recruitment_outcome_events", ["tracking_id"])

    op.create_table(
        "application_notes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("application_tracking_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_app_notes_tracking", "application_notes", ["tracking_id"])

    op.create_table(
        "interview_rounds",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("application_tracking_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("interview_type", sa.String(48), nullable=False, server_default="technical"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("status", sa.String(24), nullable=False, server_default="PROPOSED"),
        sa.Column("meeting_platform", sa.String(64), nullable=False, server_default=""),
        sa.Column("meeting_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("location", sa.String(255), nullable=False, server_default=""),
        sa.Column("interviewer_info", sa.String(512), nullable=False, server_default=""),
        sa.Column("prep_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_classification_id", sa.Uuid(), sa.ForeignKey("response_classifications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("needs_confirmation", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_interview_rounds_profile_start", "interview_rounds", ["profile_id", "starts_at"])

    op.create_table(
        "assessments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("application_tracking_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assessment_type", sa.String(48), nullable=False, server_default="coding"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("original_timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("assessment_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("source_message_id", sa.Uuid(), sa.ForeignKey("recruitment_messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_assessments_profile_deadline", "assessments", ["profile_id", "deadline_at"])

    op.create_table(
        "career_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tracking_id", sa.Uuid(), sa.ForeignKey("application_tracking_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("interview_id", sa.Uuid(), sa.ForeignKey("interview_rounds.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assessment_id", sa.Uuid(), sa.ForeignKey("assessments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(32), nullable=False, server_default="custom"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("all_day", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("original_timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("location", sa.String(255), nullable=False, server_default=""),
        sa.Column("meeting_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="CONFIRMED"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sync_policy", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_career_events_profile_range", "career_events", ["profile_id", "starts_at"])

    op.create_table(
        "calendar_event_bindings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("career_event_id", sa.Uuid(), sa.ForeignKey("career_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("calendar_id", sa.String(255), nullable=False, server_default="primary"),
        sa.Column("external_event_id", sa.String(512), nullable=False),
        sa.Column("etag_or_change_key", sa.String(512), nullable=False, server_default=""),
        sa.Column("synced_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sync_status", sa.String(24), nullable=False, server_default="synced"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.UniqueConstraint("career_event_id", "connection_id", name="uq_cal_binding_event_conn"),
    )

    op.create_table(
        "calendar_sync_cursors",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("connection_id", sa.Uuid(), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("calendar_id", sa.String(255), nullable=False, server_default="primary"),
        sa.Column("cursor_type", sa.String(32), nullable=False),
        sa.Column("cursor_value", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("connection_id", "calendar_id", name="uq_cal_cursor_conn_cal"),
    )


def downgrade():
    op.drop_table("calendar_sync_cursors")
    op.drop_table("calendar_event_bindings")
    op.drop_table("career_events")
    op.drop_table("assessments")
    op.drop_table("interview_rounds")
    op.drop_table("application_notes")
    op.drop_table("recruitment_outcome_events")
    op.drop_table("application_tracking_records")
