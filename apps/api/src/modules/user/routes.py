import logging
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Annotated
from urllib.parse import unquote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from hiristai_database.models import Profile, ResumeParse, Upload
from hiristai_database.repositories import (
    lock_profile,
    profile_for_read,
    reserve_upload,
)
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .auth import User, claims
from .resumes import LIMIT, resume_storage, validate_resume
from .schemas import ClerkUserEvent, Preferences

router = APIRouter()
logger = logging.getLogger(__name__)
UPLOAD_WRITE_WINDOW = timedelta(minutes=5)


def require_active(profile: Profile):
    if profile.deleted:
        raise HTTPException(403, "This account has been deleted.")


def view(db: Session, profile: Profile | None):
    if profile is None:
        return {"preferences": None, "resume": None, "complete": False}
    require_active(profile)
    resume = db.get(Upload, profile.resume_id) if profile.resume_id else None
    resume_view = None
    if resume:
        status = db.scalar(
            select(ResumeParse.status).where(ResumeParse.upload_id == resume.id)
        )
        resume_view = {
            "id": str(resume.id),
            "filename": resume.filename,
            "parsing": {"status": status} if status else None,
        }
    return {
        "preferences": profile.preferences,
        "resume": resume_view,
        "complete": profile.completed_at is not None,
    }


@router.get("/profile")
def read_profile(request: Request, user: User):
    # A single snapshot keeps the filename and completed state consistent during replacement.
    with request.app.state.sessions.begin() as db:
        profile = db.scalar(profile_for_read(user.user_id))
        return view(db, profile)


@router.post("/profile")
def save_preferences(request: Request, preferences: Preferences, user: User):
    with request.app.state.sessions.begin() as db:
        profile = lock_profile(db, user.user_id)
        require_active(profile)
        profile.preferences = preferences.model_dump()
        return view(db, profile)


@router.post("/profile/resume")
async def upload_resume(
    request: Request,
    user: User,
    x_upload_id: Annotated[UUID, Header()],
    x_file_name: Annotated[str, Header(max_length=1024)],
    x_previous_resume: Annotated[UUID | None, Header()] = None,
):
    filename = unquote(x_file_name)
    if not 1 <= len(filename) <= 255 or any(
        c in "/\\" or ord(c) < 32 for c in filename
    ):
        raise HTTPException(422, "Invalid résumé filename.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > LIMIT:
            raise HTTPException(413, "The résumé exceeds 5 MiB.")
        data.extend(chunk)
    body = bytes(data)
    media_type = request.headers.get("content-type", "").partition(";")[0]
    return await run_in_threadpool(
        store_resume,
        request,
        user.user_id,
        body,
        filename,
        media_type,
        x_upload_id,
        x_previous_resume,
    )


def store_resume(
    request: Request,
    clerk_id: str,
    body: bytes,
    filename: str,
    media_type: str,
    upload_id: UUID,
    previous_resume: UUID | None,
):
    validate_resume(body, filename, media_type)
    digest = sha256(body).hexdigest()
    client, bucket = resume_storage(request)
    sessions = request.app.state.sessions
    write_token = uuid4()
    # Commit the claim before contacting storage so a crash leaves a key for cleanup.
    with sessions.begin() as db:
        profile = lock_profile(db, clerk_id)
        require_active(profile)
        if not profile.preferences:
            raise HTTPException(409, "Save your preferences before adding a résumé.")
        if profile.resume_id not in (upload_id, previous_resume):
            raise HTTPException(
                409, "Your résumé changed. Refresh before replacing it."
            )
        reserved = profile.resume_id != upload_id and reserve_upload(
            db, upload_id, profile.id, filename, digest
        )
        attempt = db.get(Upload, upload_id)
        if not attempt or (attempt.profile_id, attempt.digest, attempt.filename) != (
            profile.id,
            digest,
            filename,
        ):
            raise HTTPException(409, "Choose the file again to start a new upload.")
        if profile.resume_id == attempt.id:
            return view(db, profile)
        # Completed uploads and attempts from before write claims have no expiry.
        if not reserved and attempt.write_expires_at is None:
            raise HTTPException(409, "Choose the file again to start a new upload.")
        now = datetime.now(UTC)
        if attempt.write_token and attempt.write_expires_at > now:
            raise HTTPException(409, "This upload is still in progress. Please retry.")
        attempt.write_token = write_token
        attempt.write_expires_at = now + UPLOAD_WRITE_WINDOW
        key = attempt.key

    try:
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            ContentType=media_type,
        )
        stored = client.head_object(Bucket=bucket, Key=key)
        if stored["ContentLength"] != len(body):
            raise HTTPException(503, "Upload verification failed. Please retry.")
        with sessions.begin() as db:
            profile = lock_profile(db, clerk_id)
            require_active(profile)
            if profile.resume_id != previous_resume:
                raise HTTPException(
                    409, "Your résumé changed. Refresh before replacing it."
                )
            attempt = db.get(Upload, upload_id)
            now = datetime.now(UTC)
            if (
                attempt is None
                or attempt.profile_id != profile.id
                or attempt.write_token != write_token
                or attempt.write_expires_at is None
                or attempt.write_expires_at <= now
            ):
                raise HTTPException(409, "This upload expired. Please retry.")
            attempt.write_token = None
            attempt.write_expires_at = None
            profile.resume_id = attempt.id
            profile.completed_at = profile.completed_at or now
            db.add(
                ResumeParse(
                    upload_id=attempt.id,
                    next_attempt_at=now,
                    dispatch_after=now,
                )
            )
            return view(db, profile)
    except Exception:
        # Allow immediate retries but keep the timestamp for cleanup after an
        # ambiguous storage timeout. A newer writer owns its own claim.
        try:
            with sessions.begin() as db:
                db.execute(
                    update(Upload)
                    .where(Upload.id == upload_id, Upload.write_token == write_token)
                    .values(write_token=None)
                )
        except SQLAlchemyError as exc:
            logger.warning("Could not release upload claim: %s", type(exc).__name__)
        raise


@router.post("/internal/webhooks/clerk")
def receive_event(
    request: Request,
    event: ClerkUserEvent,
    token: Annotated[dict, Depends(claims)],
):
    delivery = request.headers.get("x-clerk-svix-id")
    if (
        token["sub"] != "service:hiristai-api-gateway"
        or token.get("scope") != ["webhooks:clerk:deliver"]
        or not delivery
        or token.get("event_id") != delivery
    ):
        raise HTTPException(403, "A verified webhook delivery is required.")
    # The gateway forwards only these three verified Clerk user event types.
    data = event.data
    changed_at = data.updated_at if data.updated_at is not None else event.timestamp
    # Clerk updates can share a millisecond with creation. Prefer an update on a tie.
    event_order = ("1:" if event.type == "user.updated" else "0:") + delivery
    with request.app.state.sessions.begin() as db:
        profile = lock_profile(db, data.id)
        if not profile.deleted:
            if event.type == "user.deleted":
                profile.deleted = True
                profile.email = None
                profile.preferences = None
                profile.completed_at = None
                profile.resume_id = None
            elif (changed_at, event_order) > (profile.event_time, profile.event_id):
                profile.email = next(
                    (
                        email.email_address
                        for email in data.email_addresses
                        if email.id == data.primary_email_address_id
                    ),
                    None,
                )
                profile.event_time, profile.event_id = changed_at, event_order
    return {"received": True}
