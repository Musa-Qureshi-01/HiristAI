"""Add application preparation, approval, and automation tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_application_automation"
down_revision = "0007_resume_studio"

JsonCol = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "applications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_content_hash", sa.String(64), nullable=False),
        sa.Column("destination_url", sa.String(1024), nullable=False),
        sa.Column("ats_platform", sa.String(64), nullable=False, server_default="generic"),
        sa.Column("status", sa.String(32), nullable=False, server_default="DRAFT"),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("version_lock", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("profile_id", "job_id", name="uq_app_profile_job"),
    )
    op.create_index("ix_applications_profile_id", "applications", ["profile_id"])
    op.create_index("ix_applications_job_id", "applications", ["job_id"])
    op.create_index("ix_applications_status", "applications", ["status"])

    op.create_table(
        "application_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "candidate_context_version_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_context_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("form_schema_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("field_values_json", JsonCol, nullable=False),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("application_id", "version_number", name="uq_app_ver_num"),
    )
    op.create_index("ix_application_versions_application_id", "application_versions", ["application_id"])

    op.create_table(
        "application_questions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "application_version_id",
            sa.Uuid(),
            sa.ForeignKey("application_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("field_key", sa.String(255), nullable=False),
        sa.Column("label", sa.String(512), nullable=False),
        sa.Column("field_type", sa.String(32), nullable=False, server_default="text"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("options_json", JsonCol, nullable=False),
        sa.Column("sensitive_category", sa.String(64), nullable=True),
    )
    op.create_index("ix_application_questions_application_version_id", "application_questions", ["application_version_id"])

    op.create_table(
        "application_answers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "question_id",
            sa.Uuid(),
            sa.ForeignKey("application_questions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("proposed_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("confirmed_answer", sa.Text(), nullable=True),
        sa.Column("answer_source", sa.String(32), nullable=False, server_default="unanswered"),
        sa.Column("evidence_refs", JsonCol, nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("requires_confirmation", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_confirmed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "candidate_answer_bank",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("canonical_key", sa.String(128), nullable=False),
        sa.Column("question_pattern", sa.String(512), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("consent_reusable", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("profile_id", "canonical_key", name="uq_answer_bank_key"),
    )
    op.create_index("ix_candidate_answer_bank_profile_id", "candidate_answer_bank", ["profile_id"])

    op.create_table(
        "application_approvals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "application_version_id",
            sa.Uuid(),
            sa.ForeignKey("application_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("approval_hash", sa.String(64), nullable=False),
        sa.Column("declarations_accepted", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("approved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_application_approvals_application_id", "application_approvals", ["application_id"])
    op.create_index("ix_application_approvals_profile_id", "application_approvals", ["profile_id"])

    op.create_table(
        "application_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "application_version_id",
            sa.Uuid(),
            sa.ForeignKey("application_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_type", sa.String(24), nullable=False),
        sa.Column("resume_version_id", sa.Uuid(), nullable=True),
        sa.Column("artifact_id", sa.Uuid(), nullable=True),
        sa.Column("sha256_digest", sa.String(64), nullable=False, server_default=""),
    )
    op.create_index("ix_application_documents_application_version_id", "application_documents", ["application_version_id"])

    op.create_table(
        "application_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_type", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("blocker_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_application_runs_application_id", "application_runs", ["application_id"])

    op.create_table(
        "application_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("actor", sa.String(64), nullable=False, server_default="system"),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_application_events_application_id", "application_events", ["application_id"])

    op.create_table(
        "submission_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "application_id",
            sa.Uuid(),
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("application_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("confirmation_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("confirmation_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("artifact_key", sa.String(512), nullable=False, server_default=""),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table("submission_receipts")
    op.drop_table("application_events")
    op.drop_table("application_runs")
    op.drop_table("application_documents")
    op.drop_table("application_approvals")
    op.drop_table("candidate_answer_bank")
    op.drop_table("application_answers")
    op.drop_table("application_questions")
    op.drop_table("application_versions")
    op.drop_table("applications")
