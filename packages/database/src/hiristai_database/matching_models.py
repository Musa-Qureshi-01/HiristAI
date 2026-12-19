"""SQLAlchemy models for Candidate Context, Taxonomy, Embeddings, and Matching."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import HALFVEC, Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    cast,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

JsonCol = JSON().with_variant(JSONB(), "postgresql")
VectorCol = Vector(3072).with_variant(JSON(), "sqlite")


class CandidatePreferences(Base):
    __tablename__ = "candidate_preferences"

    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    target_roles: Mapped[list] = mapped_column(JsonCol, default=list)
    industries: Mapped[list] = mapped_column(JsonCol, default=list)
    preferred_locations: Mapped[list] = mapped_column(JsonCol, default=list)
    preferred_countries: Mapped[list] = mapped_column(JsonCol, default=list)
    expected_salary_min: Mapped[int | None] = mapped_column(Integer)
    expected_salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_currency: Mapped[str | None] = mapped_column(String(8))
    preferred_seniorities: Mapped[list] = mapped_column(JsonCol, default=list)
    preferred_employment_types: Mapped[list] = mapped_column(JsonCol, default=list)
    work_modes: Mapped[list] = mapped_column(JsonCol, default=list)
    open_to_relocation: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    work_authorization: Mapped[str | None] = mapped_column(String(64))
    requires_sponsorship: Mapped[bool | None] = mapped_column(Boolean)
    excluded_companies: Mapped[list] = mapped_column(JsonCol, default=list)
    mandatory_constraints: Mapped[dict] = mapped_column(JsonCol, default=dict)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CandidateEvidence(Base):
    __tablename__ = "candidate_evidence"
    __table_args__ = (Index("ix_candidate_evidence_profile_cat", "profile_id", "category"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(255))
    canonical_key: Mapped[str] = mapped_column(String(255), index=True)
    detail: Mapped[str | None] = mapped_column(Text)
    years: Mapped[float | None] = mapped_column(Float)
    source_type: Mapped[str] = mapped_column(String(32), default="document_extracted")
    evidence_ref: Mapped[str] = mapped_column(String(255), default="resume")
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    removed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CandidateContextVersion(Base):
    __tablename__ = "candidate_context_versions"
    __table_args__ = (UniqueConstraint("profile_id", "version", name="uq_ctx_profile_version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    context_payload: Mapped[dict] = mapped_column(JsonCol)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CandidateEmbedding(Base):
    __tablename__ = "candidate_embeddings"

    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    context_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_context_versions.id", ondelete="CASCADE")
    )
    model: Mapped[str] = mapped_column(String(128))
    dimensions: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list] = mapped_column(VectorCol)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class JobEmbedding(Base):
    __tablename__ = "job_embeddings"

    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(String(128))
    dimensions: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list] = mapped_column(VectorCol)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


Index(
    "ix_job_embeddings_hnsw",
    cast(JobEmbedding.embedding, HALFVEC(3072)).label("embedding_half"),
    postgresql_using="hnsw",
    postgresql_ops={"embedding_half": "halfvec_cosine_ops"},
).ddl_if(dialect="postgresql")


class SkillTaxonomyEntry(Base):
    __tablename__ = "skills_taxonomy"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    canonical_name: Mapped[str] = mapped_column(String(128), unique=True)
    category: Mapped[str] = mapped_column(String(64))
    aliases: Mapped[list] = mapped_column(JsonCol, default=list)
    related_skills: Mapped[list] = mapped_column(JsonCol, default=list)
    esco_uri: Mapped[str | None] = mapped_column(String(255))
    taxonomy_version: Mapped[str] = mapped_column(String(32), default="v1")


class MatchingRun(Base):
    __tablename__ = "matching_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    context_version_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(24), default="queued")
    candidates_evaluated: Mapped[int] = mapped_column(Integer, default=0)
    recommendations_written: Mapped[int] = mapped_column(Integer, default=0)
    ai_used: Mapped[bool] = mapped_column(Boolean, default=False)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MatchEvaluation(Base):
    __tablename__ = "match_evaluations"
    __table_args__ = (
        UniqueConstraint(
            "profile_id",
            "context_version_id",
            "job_id",
            "job_content_hash",
            "policy_version",
            "prompt_version",
            name="uq_match_eval_cache_key",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    context_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_context_versions.id", ondelete="CASCADE")
    )
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    job_content_hash: Mapped[str] = mapped_column(String(64))
    policy_version: Mapped[str] = mapped_column(String(32))
    prompt_version: Mapped[str] = mapped_column(String(32))
    taxonomy_version: Mapped[str] = mapped_column(String(32))
    embedding_model: Mapped[str | None] = mapped_column(String(128))

    eligibility_status: Mapped[str] = mapped_column(String(24))
    eligibility_reasons: Mapped[list] = mapped_column(JsonCol, default=list)
    deterministic_score: Mapped[float] = mapped_column(Float)
    semantic_score: Mapped[float | None] = mapped_column(Float)
    overall_score: Mapped[float] = mapped_column(Float)
    evidence_confidence: Mapped[float] = mapped_column(Float)
    dimension_scores: Mapped[dict] = mapped_column(JsonCol, default=dict)
    matched_requirements: Mapped[list] = mapped_column(JsonCol, default=list)
    skill_gaps: Mapped[list] = mapped_column(JsonCol, default=list)
    unknown_requirements: Mapped[list] = mapped_column(JsonCol, default=list)
    ai_summary: Mapped[str | None] = mapped_column(Text)
    evidence_refs: Mapped[list] = mapped_column(JsonCol, default=list)
    evaluation_mode: Mapped[str] = mapped_column(String(24), default="deterministic")
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        UniqueConstraint("profile_id", "job_id", name="uq_recommendation_profile_job"),
        Index("ix_rec_profile_status_score", "profile_id", "status", "rank_score"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    evaluation_id: Mapped[UUID] = mapped_column(
        ForeignKey("match_evaluations.id", ondelete="CASCADE")
    )
    rank_score: Mapped[float] = mapped_column(Float)
    bucket: Mapped[str] = mapped_column(String(24), default="recommended")
    status: Mapped[str] = mapped_column(String(24), default="active")
    reasons: Mapped[list] = mapped_column(JsonCol, default=list)
    stale: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RecommendationFeedback(Base):
    __tablename__ = "recommendation_feedback"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    action: Mapped[str] = mapped_column(String(24))
    rating: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
