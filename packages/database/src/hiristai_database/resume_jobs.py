"""Database transitions shared by resume dispatch and parsing."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .models import ParseStatus, Profile, ResumeParse, Upload

DISPATCH_WINDOW = timedelta(seconds=60)
RETRY_DELAYS = (10, 30, 60)


@dataclass(frozen=True)
class ResumeClaim:
    upload_id: UUID
    token: UUID
    key: str
    filename: str


def _current_jobs():
    return (
        select(ResumeParse)
        .join(Profile, Profile.resume_id == ResumeParse.upload_id)
        .where(Profile.deleted.is_(False))
    )


def overdue_resume_jobs(db: Session, cutoff: datetime) -> tuple[int, datetime | None]:
    query = _current_jobs().with_only_columns(
        func.count(ResumeParse.upload_id), func.min(ResumeParse.next_attempt_at)
    )
    # Republishing can keep moving dispatch_after without a worker claiming the job.
    count, oldest_due = db.execute(
        query.where(
            ResumeParse.status == ParseStatus.PENDING,
            ResumeParse.next_attempt_at <= cutoff,
        )
    ).one()
    return count, oldest_due


def _record_failure(
    job: ResumeParse, now: datetime, error_code: str, *, retryable: bool
) -> None:
    job.claim_token = None
    job.claim_expires_at = None
    job.error_code = error_code
    if retryable and job.attempt_count <= len(RETRY_DELAYS):
        delay = RETRY_DELAYS[job.attempt_count - 1]
        job.status = ParseStatus.PENDING
        job.next_attempt_at = now + timedelta(seconds=delay)
        job.dispatch_after = job.next_attempt_at
    else:
        job.status = ParseStatus.FAILED
        if retryable:
            job.error_code = "retry_exhausted"


def reserve_dispatch_batch(
    db: Session, now: datetime, *, limit: int = 25
) -> tuple[list[UUID], datetime]:
    locked_jobs = _current_jobs().with_for_update(of=ResumeParse, skip_locked=True)
    expired = db.scalars(
        locked_jobs.where(
            ResumeParse.status == ParseStatus.PROCESSING,
            ResumeParse.claim_expires_at <= now,
        )
        .order_by(ResumeParse.claim_expires_at)
        .limit(limit)
    )
    for job in expired:
        _record_failure(job, now, "worker_interrupted", retryable=True)

    reserved_until = now + DISPATCH_WINDOW
    pending = db.scalars(
        locked_jobs.where(
            ResumeParse.status == ParseStatus.PENDING,
            ResumeParse.next_attempt_at <= now,
            ResumeParse.dispatch_after <= now,
        )
        .order_by(
            ResumeParse.dispatch_after,
            ResumeParse.next_attempt_at,
            ResumeParse.upload_id,
        )
        .limit(limit)
    )
    upload_ids = []
    for job in pending:
        job.dispatch_after = reserved_until
        upload_ids.append(job.upload_id)
    return upload_ids, reserved_until


def release_dispatch(
    db: Session, upload_ids: list[UUID], reservation: datetime, now: datetime
) -> None:
    db.execute(
        update(ResumeParse)
        .where(
            ResumeParse.upload_id.in_(upload_ids),
            ResumeParse.status == ParseStatus.PENDING,
            ResumeParse.dispatch_after == reservation,
        )
        .values(dispatch_after=now)
    )


def _lock_current_upload(db: Session, upload_id: UUID) -> Upload | None:
    # Match the lock order used by upload finalization and cleanup.
    return db.scalar(
        select(Upload)
        .join(Profile, Profile.id == Upload.profile_id)
        .where(
            Upload.id == upload_id,
            Profile.resume_id == upload_id,
            Profile.deleted.is_(False),
        )
        .with_for_update(of=Profile)
    )


def claim_resume(db: Session, upload_id: UUID, hard_limit: float) -> ResumeClaim | None:
    upload = _lock_current_upload(db, upload_id)
    if upload is None:
        return None
    job = db.get(ResumeParse, upload_id, with_for_update=True)
    now = datetime.now(UTC)
    if job is None or job.status != ParseStatus.PENDING or job.next_attempt_at > now:
        return None

    token = uuid4()
    job.status = ParseStatus.PROCESSING
    job.attempt_count += 1
    job.claim_token = token
    job.claim_expires_at = now + timedelta(seconds=hard_limit + 60)
    job.error_code = None
    return ResumeClaim(upload_id, token, upload.key, upload.filename)


def finish_resume(
    db: Session,
    claim: ResumeClaim,
    *,
    result: dict | None = None,
    error_code: str = "parse_failed",
    retryable: bool = False,
) -> bool:
    if _lock_current_upload(db, claim.upload_id) is None:
        return False
    job = db.get(ResumeParse, claim.upload_id, with_for_update=True)
    now = datetime.now(UTC)
    if (
        job is None
        or job.status != ParseStatus.PROCESSING
        or job.claim_token != claim.token
        or job.claim_expires_at is None
        or job.claim_expires_at <= now
    ):
        return False

    if result is None:
        _record_failure(job, now, error_code, retryable=retryable)
    else:
        job.result = result
        job.status = ParseStatus.PARSED
        job.claim_token = None
        job.claim_expires_at = None
    return True
