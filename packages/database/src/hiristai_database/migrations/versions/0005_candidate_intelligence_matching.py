"""Add candidate intelligence, taxonomy, embeddings, and matching tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_candidate_matching"
down_revision = "0004_jobs_discovery_intelligence"

JsonCol = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade():
    op.create_table(
        "candidate_preferences",
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("target_roles", JsonCol, nullable=False),
        sa.Column("industries", JsonCol, nullable=False),
        sa.Column("preferred_locations", JsonCol, nullable=False),
        sa.Column("preferred_countries", JsonCol, nullable=False),
        sa.Column("expected_salary_min", sa.Integer()),
        sa.Column("expected_salary_max", sa.Integer()),
        sa.Column("salary_currency", sa.String(8)),
        sa.Column("preferred_seniorities", JsonCol, nullable=False),
        sa.Column("preferred_employment_types", JsonCol, nullable=False),
        sa.Column("work_modes", JsonCol, nullable=False),
        sa.Column("open_to_relocation", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("work_authorization", sa.String(64)),
        sa.Column("requires_sponsorship", sa.Boolean()),
        sa.Column("excluded_companies", JsonCol, nullable=False),
        sa.Column("mandatory_constraints", JsonCol, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "candidate_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("canonical_key", sa.String(255), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("years", sa.Float()),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("evidence_ref", sa.String(255), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("removed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_candidate_evidence_profile_id", "candidate_evidence", ["profile_id"])
    op.create_index("ix_candidate_evidence_canonical_key", "candidate_evidence", ["canonical_key"])
    op.create_index(
        "ix_candidate_evidence_profile_cat", "candidate_evidence", ["profile_id", "category"]
    )

    op.create_table(
        "candidate_context_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("context_payload", JsonCol, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("profile_id", "version", name="uq_ctx_profile_version"),
    )
    op.create_index(
        "ix_candidate_context_versions_profile_id", "candidate_context_versions", ["profile_id"]
    )

    op.create_table(
        "candidate_embeddings",
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "context_version_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_context_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding", JsonCol, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "job_embeddings",
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding", JsonCol, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "skills_taxonomy",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("canonical_name", sa.String(128), nullable=False, unique=True),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("aliases", JsonCol, nullable=False),
        sa.Column("related_skills", JsonCol, nullable=False),
        sa.Column("esco_uri", sa.String(255)),
        sa.Column("taxonomy_version", sa.String(32), nullable=False),
    )

    op.create_table(
        "matching_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("context_version_id", sa.Uuid()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("candidates_evaluated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recommendations_written", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ai_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("duration_ms", sa.Float()),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_matching_runs_profile_id", "matching_runs", ["profile_id"])

    op.create_table(
        "match_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "context_version_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_context_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("job_content_hash", sa.String(64), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("taxonomy_version", sa.String(32), nullable=False),
        sa.Column("embedding_model", sa.String(128)),
        sa.Column("eligibility_status", sa.String(24), nullable=False),
        sa.Column("eligibility_reasons", JsonCol, nullable=False),
        sa.Column("deterministic_score", sa.Float(), nullable=False),
        sa.Column("semantic_score", sa.Float()),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("evidence_confidence", sa.Float(), nullable=False),
        sa.Column("dimension_scores", JsonCol, nullable=False),
        sa.Column("matched_requirements", JsonCol, nullable=False),
        sa.Column("skill_gaps", JsonCol, nullable=False),
        sa.Column("unknown_requirements", JsonCol, nullable=False),
        sa.Column("ai_summary", sa.Text()),
        sa.Column("evidence_refs", JsonCol, nullable=False),
        sa.Column("evaluation_mode", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "profile_id",
            "context_version_id",
            "job_id",
            "job_content_hash",
            "policy_version",
            "prompt_version",
            name="uq_match_eval_cache_key",
        ),
    )
    op.create_index("ix_match_evaluations_profile_id", "match_evaluations", ["profile_id"])
    op.create_index("ix_match_evaluations_job_id", "match_evaluations", ["job_id"])

    op.create_table(
        "recommendations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "evaluation_id",
            sa.Uuid(),
            sa.ForeignKey("match_evaluations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rank_score", sa.Float(), nullable=False),
        sa.Column("bucket", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("reasons", JsonCol, nullable=False),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("profile_id", "job_id", name="uq_recommendation_profile_job"),
    )
    op.create_index(
        "ix_rec_profile_status_score", "recommendations", ["profile_id", "status", "rank_score"]
    )

    op.create_table(
        "recommendation_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("rating", sa.Integer()),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_recommendation_feedback_profile_id", "recommendation_feedback", ["profile_id"])


def downgrade():
    op.drop_table("recommendation_feedback")
    op.drop_table("recommendations")
    op.drop_table("match_evaluations")
    op.drop_table("matching_runs")
    op.drop_table("skills_taxonomy")
    op.drop_table("job_embeddings")
    op.drop_table("candidate_embeddings")
    op.drop_table("candidate_context_versions")
    op.drop_table("candidate_evidence")
    op.drop_table("candidate_preferences")
