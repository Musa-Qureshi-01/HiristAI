"""Repository layer for Resume Studio & Intelligence (enforces profile_id ownership)."""

from __future__ import annotations

from uuid import UUID

from hiristai_database.models import Profile
from hiristai_database.resume_models import (
    CoverLetter,
    CoverLetterVersion,
    DocumentArtifact,
    Resume,
    ResumeAssessment,
    ResumeSuggestion,
    ResumeVersion,
    TailoringRun,
)
from sqlalchemy import desc, select
from sqlalchemy.orm import Session


def get_active_profile(db: Session, clerk_id: str) -> Profile | None:
    return db.scalar(
        select(Profile).where(Profile.clerk_id == clerk_id, Profile.deleted.is_(False))
    )


def list_resumes(db: Session, profile_id: UUID) -> list[Resume]:
    return list(
        db.scalars(
            select(Resume)
            .where(Resume.profile_id == profile_id, Resume.deleted.is_(False))
            .order_by(desc(Resume.is_master), desc(Resume.updated_at))
        ).all()
    )


def get_owned_resume(db: Session, resume_id: UUID, profile_id: UUID) -> Resume | None:
    return db.scalar(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.profile_id == profile_id,
            Resume.deleted.is_(False),
        )
    )


def list_resume_versions(db: Session, resume_id: UUID) -> list[ResumeVersion]:
    return list(
        db.scalars(
            select(ResumeVersion)
            .where(ResumeVersion.resume_id == resume_id)
            .order_by(desc(ResumeVersion.version_number))
        ).all()
    )


def get_resume_version(db: Session, version_id: UUID, resume_id: UUID) -> ResumeVersion | None:
    return db.scalar(
        select(ResumeVersion).where(
            ResumeVersion.id == version_id, ResumeVersion.resume_id == resume_id
        )
    )


def next_version_number(db: Session, resume_id: UUID) -> int:
    latest = db.scalar(
        select(ResumeVersion.version_number)
        .where(ResumeVersion.resume_id == resume_id)
        .order_by(desc(ResumeVersion.version_number))
        .limit(1)
    )
    return (latest or 0) + 1


def get_owned_tailoring_run(db: Session, run_id: UUID, profile_id: UUID) -> TailoringRun | None:
    return db.scalar(
        select(TailoringRun).where(
            TailoringRun.id == run_id, TailoringRun.profile_id == profile_id
        )
    )


def list_suggestions(db: Session, tailoring_run_id: UUID) -> list[ResumeSuggestion]:
    return list(
        db.scalars(
            select(ResumeSuggestion).where(ResumeSuggestion.tailoring_run_id == tailoring_run_id)
        ).all()
    )


def get_owned_suggestion(
    db: Session, suggestion_id: UUID, profile_id: UUID
) -> ResumeSuggestion | None:
    return db.scalar(
        select(ResumeSuggestion)
        .join(TailoringRun, TailoringRun.id == ResumeSuggestion.tailoring_run_id)
        .where(ResumeSuggestion.id == suggestion_id, TailoringRun.profile_id == profile_id)
    )


def get_owned_cover_letter(db: Session, cl_id: UUID, profile_id: UUID) -> CoverLetter | None:
    return db.scalar(
        select(CoverLetter).where(
            CoverLetter.id == cl_id,
            CoverLetter.profile_id == profile_id,
            CoverLetter.deleted.is_(False),
        )
    )


def get_latest_cover_letter_version(
    db: Session, cover_letter_id: UUID
) -> CoverLetterVersion | None:
    return db.scalar(
        select(CoverLetterVersion)
        .where(CoverLetterVersion.cover_letter_id == cover_letter_id)
        .order_by(desc(CoverLetterVersion.version_number))
        .limit(1)
    )


def get_owned_artifact(db: Session, artifact_id: UUID, profile_id: UUID) -> DocumentArtifact | None:
    return db.scalar(
        select(DocumentArtifact).where(
            DocumentArtifact.id == artifact_id,
            DocumentArtifact.profile_id == profile_id,
        )
    )


def list_assessments_for_version(db: Session, version_id: UUID) -> list[ResumeAssessment]:
    return list(
        db.scalars(
            select(ResumeAssessment)
            .where(ResumeAssessment.resume_version_id == version_id)
            .order_by(desc(ResumeAssessment.created_at))
        ).all()
    )
