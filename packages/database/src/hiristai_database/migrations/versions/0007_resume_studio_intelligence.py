"""Add Resume Studio, tailoring, ATS assessment, cover letter, and artifact tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_resume_studio"
down_revision = "0006_pgvector_embeddings"

JsonCol = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "resume_templates",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("category", sa.String(32), nullable=False, server_default="single_column"),
        sa.Column("ats_safe", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("version", sa.String(16), nullable=False, server_default="v1"),
        sa.Column("default_layout", JsonCol, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
    )

    op.create_table(
        "resumes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("is_master", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("locked_sections", JsonCol, nullable=False),
        sa.Column("template_id", sa.String(64), nullable=False, server_default="onyx"),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("version_lock", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resumes_profile_id", "resumes", ["profile_id"])

    op.create_table(
        "resume_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("resume_id", sa.Uuid(), sa.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("parent_version_id", sa.Uuid(), nullable=True),
        sa.Column(
            "candidate_context_version_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_context_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("target_job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job_content_hash", sa.String(64), nullable=True),
        sa.Column("template_id", sa.String(64), nullable=False, server_default="onyx"),
        sa.Column("template_version", sa.String(16), nullable=False, server_default="v1"),
        sa.Column("content_json", JsonCol, nullable=False),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("resume_id", "version_number", name="uq_resume_ver_num"),
    )
    op.create_index("ix_resume_versions_resume_id", "resume_versions", ["resume_id"])
    op.create_index("ix_resume_versions_target_job_id", "resume_versions", ["target_job_id"])

    op.create_table(
        "tailoring_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resume_id", sa.Uuid(), sa.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "master_resume_version_id",
            sa.Uuid(),
            sa.ForeignKey("resume_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_content_hash", sa.String(64), nullable=False),
        sa.Column(
            "candidate_context_version_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_context_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("prompt_version", sa.String(16), nullable=False, server_default="v1"),
        sa.Column("policy_version", sa.String(16), nullable=False, server_default="v1"),
        sa.Column("model_used", sa.String(128), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_tailoring_runs_profile_id", "tailoring_runs", ["profile_id"])
    op.create_index("ix_tailoring_runs_target_job_id", "tailoring_runs", ["target_job_id"])

    op.create_table(
        "resume_suggestions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tailoring_run_id",
            sa.Uuid(),
            sa.ForeignKey("tailoring_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("section_key", sa.String(64), nullable=False),
        sa.Column("item_id", sa.String(128), nullable=True),
        sa.Column("field_path", sa.String(255), nullable=False),
        sa.Column("before_text", sa.Text(), nullable=False),
        sa.Column("after_text", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence_refs", JsonCol, nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("edited_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resume_suggestions_tailoring_run_id", "resume_suggestions", ["tailoring_run_id"])

    op.create_table(
        "resume_assessments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "resume_version_id",
            sa.Uuid(),
            sa.ForeignKey("resume_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("policy_version", sa.String(16), nullable=False, server_default="v1"),
        sa.Column("keyword_coverage", sa.Float(), nullable=True),
        sa.Column("skills_coverage", sa.Float(), nullable=True),
        sa.Column("title_match", sa.Float(), nullable=True),
        sa.Column("section_completeness", sa.Float(), nullable=True),
        sa.Column("date_consistency", sa.Float(), nullable=True),
        sa.Column("overall_alignment", sa.Float(), nullable=False),
        sa.Column("parseability_score", sa.Float(), nullable=True),
        sa.Column("readability_issues", JsonCol, nullable=False),
        sa.Column("matched_keywords", JsonCol, nullable=False),
        sa.Column("missing_keywords", JsonCol, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resume_assessments_resume_version_id", "resume_assessments", ["resume_version_id"])

    op.create_table(
        "cover_letters",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resume_id", sa.Uuid(), sa.ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cover_letters_profile_id", "cover_letters", ["profile_id"])

    op.create_table(
        "cover_letter_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "cover_letter_id",
            sa.Uuid(),
            sa.ForeignKey("cover_letters.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "candidate_context_version_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_context_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tone", sa.String(32), nullable=False, server_default="professional"),
        sa.Column("recipient_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("recipient_company", sa.String(200), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("evidence_refs", JsonCol, nullable=False),
        sa.Column("prompt_version", sa.String(16), nullable=False, server_default="v1"),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("cover_letter_id", "version_number", name="uq_cl_ver_num"),
    )
    op.create_index("ix_cover_letter_versions_cover_letter_id", "cover_letter_versions", ["cover_letter_id"])

    op.create_table(
        "document_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_type", sa.String(24), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("format", sa.String(16), nullable=False),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("sha256_digest", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("docling_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("docling_text_ratio", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_document_artifacts_profile_id", "document_artifacts", ["profile_id"])
    op.create_index("ix_document_artifacts_version_id", "document_artifacts", ["version_id"])


def downgrade():
    op.drop_table("document_artifacts")
    op.drop_table("cover_letter_versions")
    op.drop_table("cover_letters")
    op.drop_table("resume_assessments")
    op.drop_table("resume_suggestions")
    op.drop_table("tailoring_runs")
    op.drop_table("resume_versions")
    op.drop_table("resumes")
    op.drop_table("resume_templates")
