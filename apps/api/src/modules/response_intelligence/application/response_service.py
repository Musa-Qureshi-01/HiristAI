"""Application services for Email Intelligence & Response Review / Correlation (TASK-09A)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from hiristai_database.application_models import Application
from hiristai_database.integration_models import (
    IntegrationConnection,
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from hiristai_database.job_models import Job, OutboxEvent
from hiristai_database.models import Profile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..schemas import (
    CorrectClassificationRequest,
    LinkApplicationRequest,
    MessageListResponse,
    RecruitmentMessageDetail,
    RecruitmentMessageSummary,
    ResponseClassificationView,
    ResponseListResponse,
)


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def list_messages(
    db: Session,
    clerk_id: str,
    *,
    connection_id: UUID | None = None,
    category: str | None = None,
    query: str | None = None,
    limit: int = 30,
) -> MessageListResponse:
    profile = _require_profile(db, clerk_id)
    stmt = (
        select(RecruitmentMessage, ResponseClassification, IntegrationConnection)
        .outerjoin(ResponseClassification, ResponseClassification.message_id == RecruitmentMessage.id)
        .join(IntegrationConnection, IntegrationConnection.id == RecruitmentMessage.connection_id)
        .where(RecruitmentMessage.profile_id == profile.id)
    )
    if connection_id is not None:
        stmt = stmt.where(RecruitmentMessage.connection_id == connection_id)
    if category:
        stmt = stmt.where(ResponseClassification.category == category)
    if query and query.strip():
        q_like = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                RecruitmentMessage.subject.ilike(q_like),
                RecruitmentMessage.sender_email.ilike(q_like),
                RecruitmentMessage.snippet.ilike(q_like),
            )
        )
    stmt = stmt.order_by(RecruitmentMessage.received_at.desc()).limit(min(limit, 100))

    items: list[RecruitmentMessageSummary] = []
    for msg, cls_row, conn in db.execute(stmt).all():
        link = (
            db.scalar(
                select(ResponseApplicationLink).where(
                    ResponseApplicationLink.classification_id == cls_row.id,
                    ResponseApplicationLink.is_active.is_(True),
                )
            )
            if cls_row
            else None
        )
        items.append(
            RecruitmentMessageSummary(
                id=msg.id,
                connection_id=msg.connection_id,
                provider=conn.provider,
                sender_email=msg.sender_email,
                sender_name=msg.sender_name,
                sender_domain=msg.sender_domain,
                subject=msg.subject,
                snippet=msg.snippet,
                source_web_url=msg.source_web_url,
                received_at=msg.received_at,
                category=cls_row.category if cls_row else None,
                confidence=cls_row.confidence if cls_row else None,
                needs_review=cls_row.needs_review if cls_row else False,
                linked_application_id=link.application_id if link else None,
            )
        )
    return MessageListResponse(items=items, next_cursor=None)


def get_message_detail(db: Session, clerk_id: str, message_id: UUID) -> RecruitmentMessageDetail:
    profile = _require_profile(db, clerk_id)
    msg = db.scalar(
        select(RecruitmentMessage).where(
            RecruitmentMessage.id == message_id,
            RecruitmentMessage.profile_id == profile.id,
        )
    )
    if msg is None:
        raise HTTPException(404, "Recruitment message not found.")
    conn = db.get(IntegrationConnection, msg.connection_id)
    cls_row = db.scalar(select(ResponseClassification).where(ResponseClassification.message_id == msg.id))
    link = (
        db.scalar(
            select(ResponseApplicationLink).where(
                ResponseApplicationLink.classification_id == cls_row.id,
                ResponseApplicationLink.is_active.is_(True),
            )
        )
        if cls_row
        else None
    )
    return RecruitmentMessageDetail(
        id=msg.id,
        connection_id=msg.connection_id,
        provider=conn.provider if conn else "unknown",
        sender_email=msg.sender_email,
        sender_name=msg.sender_name,
        sender_domain=msg.sender_domain,
        subject=msg.subject,
        snippet=msg.snippet,
        source_web_url=msg.source_web_url,
        received_at=msg.received_at,
        category=cls_row.category if cls_row else None,
        confidence=cls_row.confidence if cls_row else None,
        needs_review=cls_row.needs_review if cls_row else False,
        linked_application_id=link.application_id if link else None,
        sanitized_html=msg.sanitized_html,
        body_text=msg.body_text,
        extracted_links=list(msg.extracted_links_json or []),
        employer_name=cls_row.employer_name if cls_row else "",
        job_title=cls_row.job_title if cls_row else "",
        requisition_id=cls_row.requisition_id if cls_row else "",
        confirmation_id=cls_row.confirmation_id if cls_row else "",
        meeting_url=cls_row.meeting_url if cls_row else "",
        requested_action=cls_row.requested_action if cls_row else "",
        evidence_refs=list(cls_row.evidence_refs_json or []) if cls_row else [],
    )


def _cls_to_view(db: Session, cls_row: ResponseClassification, msg: RecruitmentMessage) -> ResponseClassificationView:
    link = db.scalar(
        select(ResponseApplicationLink).where(
            ResponseApplicationLink.classification_id == cls_row.id,
            ResponseApplicationLink.is_active.is_(True),
        )
    )
    app_title: str | None = None
    if link is not None:
        app = db.get(Application, link.application_id)
        if app is not None:
            job = db.get(Job, app.job_id)
            app_title = f"{job.title} @ {job.company_name}" if job else str(app.id)

    return ResponseClassificationView(
        id=cls_row.id,
        message_id=cls_row.message_id,
        subject=msg.subject,
        sender_email=msg.sender_email,
        received_at=msg.received_at,
        category=cls_row.category,
        classification_source=cls_row.classification_source,
        classifier_version=cls_row.classifier_version,
        employer_name=cls_row.employer_name,
        job_title=cls_row.job_title,
        requisition_id=cls_row.requisition_id,
        confirmation_id=cls_row.confirmation_id,
        deadline_at=cls_row.deadline_at,
        interview_at=cls_row.interview_at,
        interview_timezone=cls_row.interview_timezone,
        meeting_url=cls_row.meeting_url,
        requested_action=cls_row.requested_action,
        evidence_refs=list(cls_row.evidence_refs_json or []),
        confidence=cls_row.confidence,
        needs_review=cls_row.needs_review,
        reviewed_at=cls_row.reviewed_at,
        linked_application_id=link.application_id if link else None,
        linked_application_title=app_title,
    )


def list_responses(
    db: Session,
    clerk_id: str,
    *,
    category: str | None = None,
    needs_review: bool | None = None,
    application_id: UUID | None = None,
    limit: int = 40,
) -> ResponseListResponse:
    profile = _require_profile(db, clerk_id)
    stmt = (
        select(ResponseClassification, RecruitmentMessage)
        .join(RecruitmentMessage, RecruitmentMessage.id == ResponseClassification.message_id)
        .where(ResponseClassification.profile_id == profile.id)
    )
    if category:
        stmt = stmt.where(ResponseClassification.category == category)
    if needs_review is not None:
        stmt = stmt.where(ResponseClassification.needs_review.is_(needs_review))
    if application_id is not None:
        stmt = stmt.join(
            ResponseApplicationLink,
            ResponseApplicationLink.classification_id == ResponseClassification.id,
        ).where(
            ResponseApplicationLink.application_id == application_id,
            ResponseApplicationLink.is_active.is_(True),
        )
    stmt = stmt.order_by(RecruitmentMessage.received_at.desc()).limit(min(limit, 100))
    items = [_cls_to_view(db, cls_row, msg) for cls_row, msg in db.execute(stmt).all()]
    return ResponseListResponse(items=items, next_cursor=None)


def correct_classification(
    db: Session, clerk_id: str, classification_id: UUID, payload: CorrectClassificationRequest
) -> ResponseClassificationView:
    profile = _require_profile(db, clerk_id)
    cls_row = db.scalar(
        select(ResponseClassification).where(
            ResponseClassification.id == classification_id,
            ResponseClassification.profile_id == profile.id,
        )
    )
    if cls_row is None:
        raise HTTPException(404, "Response classification not found.")

    if payload.category is not None:
        cls_row.category = payload.category
        cls_row.classification_source = "manual"
    if payload.employer_name is not None:
        cls_row.employer_name = payload.employer_name
    if payload.job_title is not None:
        cls_row.job_title = payload.job_title
    if payload.requested_action is not None:
        cls_row.requested_action = payload.requested_action
    if payload.mark_reviewed:
        cls_row.needs_review = False
        cls_row.reviewed_at = datetime.now(UTC)

    msg = db.get(RecruitmentMessage, cls_row.message_id)
    assert msg is not None
    db.flush()
    return _cls_to_view(db, cls_row, msg)


def link_response_to_application(
    db: Session, clerk_id: str, classification_id: UUID, payload: LinkApplicationRequest
) -> ResponseClassificationView:
    profile = _require_profile(db, clerk_id)
    cls_row = db.scalar(
        select(ResponseClassification).where(
            ResponseClassification.id == classification_id,
            ResponseClassification.profile_id == profile.id,
        )
    )
    if cls_row is None:
        raise HTTPException(404, "Response classification not found.")

    app = db.scalar(
        select(Application).where(
            Application.id == payload.application_id,
            Application.profile_id == profile.id,
        )
    )
    if app is None:
        raise HTTPException(404, "Target application not found.")

    for old in db.scalars(
        select(ResponseApplicationLink).where(
            ResponseApplicationLink.classification_id == cls_row.id,
            ResponseApplicationLink.is_active.is_(True),
        )
    ):
        old.is_active = False

    db.add(
        ResponseApplicationLink(
            classification_id=cls_row.id,
            application_id=app.id,
            profile_id=profile.id,
            link_source="manual",
            confidence=1.0,
            is_active=True,
            notes=payload.notes[:500],
        )
    )
    cls_row.needs_review = False
    cls_row.reviewed_at = datetime.now(UTC)

    idem = f"resp:manual_link:{cls_row.id}:{app.id}"
    if db.scalar(select(OutboxEvent.id).where(OutboxEvent.idempotency_key == idem)) is None:
        db.add(
            OutboxEvent(
                aggregate_type="response_classification",
                aggregate_id=str(cls_row.id),
                event_type="recruitment.response_linked",
                payload={
                    "schema_version": "1.0",
                    "profile_id": str(profile.id),
                    "classification_id": str(cls_row.id),
                    "application_id": str(app.id),
                },
                idempotency_key=idem,
            )
        )

    msg = db.get(RecruitmentMessage, cls_row.message_id)
    assert msg is not None
    db.flush()
    return _cls_to_view(db, cls_row, msg)


def unlink_response(db: Session, clerk_id: str, classification_id: UUID) -> ResponseClassificationView:
    profile = _require_profile(db, clerk_id)
    cls_row = db.scalar(
        select(ResponseClassification).where(
            ResponseClassification.id == classification_id,
            ResponseClassification.profile_id == profile.id,
        )
    )
    if cls_row is None:
        raise HTTPException(404, "Response classification not found.")

    for old in db.scalars(
        select(ResponseApplicationLink).where(
            ResponseApplicationLink.classification_id == cls_row.id,
            ResponseApplicationLink.is_active.is_(True),
        )
    ):
        old.is_active = False

    cls_row.needs_review = True
    msg = db.get(RecruitmentMessage, cls_row.message_id)
    assert msg is not None
    db.flush()
    return _cls_to_view(db, cls_row, msg)

