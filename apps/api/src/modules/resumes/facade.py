"""Stable internal contract for TASK-08 (Application Automation) to consume approved packages."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from hiristai_database.resume_models import (
    CoverLetter,
    CoverLetterVersion,
    DocumentArtifact,
    Resume,
    ResumeVersion,
)
from sqlalchemy import desc, select
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ApprovedArtifactRef:
    artifact_id: UUID
    format: str
    object_key: str
    sha256_digest: str
    size_bytes: int
    docling_verified: bool


@dataclass(frozen=True)
class ApprovedResumePackage:
    resume_id: UUID
    version_id: UUID
    version_number: int
    target_job_id: UUID | None
    candidate_context_version_id: UUID | None
    template_id: str
    content_json: dict
    artifacts: list[ApprovedArtifactRef]


def get_approved_resume_package(
    db: Session,
    *,
    profile_id: UUID,
    resume_id: UUID,
    version_id: UUID | None = None,
) -> ApprovedResumePackage | None:
    """Return an explicitly approved ResumeVersion and its artifacts for a candidate."""
    resume = db.scalar(
        select(Resume).where(
            Resume.id == resume_id,
            Resume.profile_id == profile_id,
            Resume.deleted.is_(False),
        )
    )
    if resume is None:
        return None
    target_ver_id = version_id or resume.current_version_id
    if target_ver_id is None:
        return None
    ver = db.scalar(
        select(ResumeVersion).where(
            ResumeVersion.id == target_ver_id,
            ResumeVersion.resume_id == resume.id,
            ResumeVersion.is_approved.is_(True),
        )
    )
    if ver is None:
        return None
    arts = db.scalars(
        select(DocumentArtifact)
        .where(
            DocumentArtifact.profile_id == profile_id,
            DocumentArtifact.document_type == "resume",
            DocumentArtifact.version_id == ver.id,
        )
        .order_by(desc(DocumentArtifact.created_at))
    ).all()
    return ApprovedResumePackage(
        resume_id=resume.id,
        version_id=ver.id,
        version_number=ver.version_number,
        target_job_id=ver.target_job_id,
        candidate_context_version_id=ver.candidate_context_version_id,
        template_id=ver.template_id,
        content_json=ver.content_json,
        artifacts=[
            ApprovedArtifactRef(
                artifact_id=a.id,
                format=a.format,
                object_key=a.object_key,
                sha256_digest=a.sha256_digest,
                size_bytes=a.size_bytes,
                docling_verified=a.docling_verified,
            )
            for a in arts
        ],
    )


def get_approved_cover_letter(
    db: Session,
    *,
    profile_id: UUID,
    cover_letter_id: UUID,
) -> CoverLetterVersion | None:
    """Return the latest explicitly approved CoverLetterVersion for a candidate."""
    cl = db.scalar(
        select(CoverLetter).where(
            CoverLetter.id == cover_letter_id,
            CoverLetter.profile_id == profile_id,
            CoverLetter.deleted.is_(False),
        )
    )
    if cl is None:
        return None
    return db.scalar(
        select(CoverLetterVersion)
        .where(
            CoverLetterVersion.cover_letter_id == cl.id,
            CoverLetterVersion.is_approved.is_(True),
        )
        .order_by(desc(CoverLetterVersion.version_number))
        .limit(1)
    )
