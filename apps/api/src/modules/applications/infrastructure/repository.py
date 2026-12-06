"""Repository layer for Applications (enforces profile_id ownership)."""

from __future__ import annotations

from uuid import UUID

from hiristai_database.application_models import (
    Application,
    ApplicationAnswer,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationEvent,
    ApplicationQuestion,
    ApplicationRun,
    ApplicationVersion,
    CandidateAnswerBank,
    SubmissionReceipt,
)
from hiristai_database.models import Profile
from sqlalchemy import desc, select
from sqlalchemy.orm import Session


def get_active_profile(db: Session, clerk_id: str) -> Profile | None:
    return db.scalar(
        select(Profile).where(Profile.clerk_id == clerk_id, Profile.deleted.is_(False))
    )


def list_applications(db: Session, profile_id: UUID) -> list[Application]:
    return list(
        db.scalars(
            select(Application)
            .where(Application.profile_id == profile_id, Application.deleted.is_(False))
            .order_by(desc(Application.updated_at))
        ).all()
    )


def get_owned_application(db: Session, app_id: UUID, profile_id: UUID) -> Application | None:
    return db.scalar(
        select(Application).where(
            Application.id == app_id,
            Application.profile_id == profile_id,
            Application.deleted.is_(False),
        )
    )


def get_application_by_job(db: Session, profile_id: UUID, job_id: UUID) -> Application | None:
    return db.scalar(
        select(Application).where(
            Application.profile_id == profile_id,
            Application.job_id == job_id,
            Application.deleted.is_(False),
        )
    )


def get_version(db: Session, version_id: UUID) -> ApplicationVersion | None:
    return db.get(ApplicationVersion, version_id)


def list_questions_with_answers(
    db: Session, version_id: UUID
) -> list[tuple[ApplicationQuestion, ApplicationAnswer | None]]:
    questions = db.scalars(
        select(ApplicationQuestion).where(ApplicationQuestion.application_version_id == version_id)
    ).all()
    out: list[tuple[ApplicationQuestion, ApplicationAnswer | None]] = []
    for q in questions:
        ans = db.scalar(select(ApplicationAnswer).where(ApplicationAnswer.question_id == q.id))
        out.append((q, ans))
    return out


def list_documents(db: Session, version_id: UUID) -> list[ApplicationDocument]:
    return list(
        db.scalars(
            select(ApplicationDocument).where(ApplicationDocument.application_version_id == version_id)
        ).all()
    )


def get_latest_approval(db: Session, app_id: UUID, version_id: UUID) -> ApplicationApproval | None:
    return db.scalar(
        select(ApplicationApproval)
        .where(
            ApplicationApproval.application_id == app_id,
            ApplicationApproval.application_version_id == version_id,
        )
        .order_by(desc(ApplicationApproval.approved_at))
        .limit(1)
    )


def list_active_approvals(db: Session, app_id: UUID) -> list[ApplicationApproval]:
    return list(
        db.scalars(
            select(ApplicationApproval).where(
                ApplicationApproval.application_id == app_id,
                ApplicationApproval.revoked_at.is_(None),
            )
        ).all()
    )


def list_events(db: Session, app_id: UUID) -> list[ApplicationEvent]:
    return list(
        db.scalars(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == app_id)
            .order_by(desc(ApplicationEvent.created_at))
        ).all()
    )


def get_receipt(db: Session, app_id: UUID) -> SubmissionReceipt | None:
    return db.scalar(select(SubmissionReceipt).where(SubmissionReceipt.application_id == app_id))


def get_owned_run(db: Session, run_id: UUID, profile_id: UUID) -> ApplicationRun | None:
    return db.scalar(
        select(ApplicationRun)
        .join(Application, Application.id == ApplicationRun.application_id)
        .where(ApplicationRun.id == run_id, Application.profile_id == profile_id)
    )


def list_answer_bank(db: Session, profile_id: UUID) -> list[CandidateAnswerBank]:
    return list(
        db.scalars(
            select(CandidateAnswerBank)
            .where(CandidateAnswerBank.profile_id == profile_id)
            .order_by(CandidateAnswerBank.canonical_key)
        ).all()
    )
