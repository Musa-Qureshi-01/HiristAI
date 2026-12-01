from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated
from urllib.parse import unquote
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from .auth import User, claims
from .models import Profile, Upload
from .resumes import LIMIT, resume_storage, validate_resume
from .schemas import ClerkUserEvent, Preferences

router = APIRouter()


async def session(request: Request):
    async with request.app.state.sessions() as db:
        yield db


Database = Annotated[AsyncSession, Depends(session)]


async def lock_profile(db: AsyncSession, clerk_id: str) -> Profile:
    await db.execute(
        insert(Profile)
        .values(clerk_id=clerk_id)
        .on_conflict_do_nothing(index_elements=["clerk_id"])
    )
    query = select(Profile).where(Profile.clerk_id == clerk_id).with_for_update()
    return (await db.scalars(query.execution_options(populate_existing=True))).one()


def require_active(profile: Profile):
    if profile.deleted:
        raise HTTPException(403, "This account has been deleted.")


async def view(db: AsyncSession, profile: Profile | None):
    if profile is None:
        return {"preferences": None, "resume": None, "complete": False}
    require_active(profile)
    resume = await db.get(Upload, profile.resume_id) if profile.resume_id else None
    return {
        "preferences": profile.preferences,
        "resume": {"id": str(resume.id), "filename": resume.filename}
        if resume
        else None,
        "complete": profile.completed_at is not None,
    }


@router.get("/profile")
async def read_profile(user: User, db: Database):
    # A single snapshot keeps the filename and completed state consistent during replacement.
    async with db.begin():
        profile = await db.scalar(
            select(Profile)
            .where(Profile.clerk_id == user.user_id)
            .with_for_update(read=True)
        )
        return await view(db, profile)


@router.post("/profile")
async def save_preferences(preferences: Preferences, user: User, db: Database):
    async with db.begin():
        profile = await lock_profile(db, user.user_id)
        require_active(profile)
        profile.preferences = preferences.model_dump()
        return await view(db, profile)


@router.post("/profile/resume")
async def upload_resume(
    request: Request,
    user: User,
    db: Database,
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
    await run_in_threadpool(validate_resume, body, filename, media_type)
    digest = sha256(body).hexdigest()
    client, bucket = resume_storage(request)

    # Reserve the key before contacting storage. The cleaner can recover after a process crash.
    async with db.begin():
        profile = await lock_profile(db, user.user_id)
        require_active(profile)
        if not profile.preferences:
            raise HTTPException(409, "Save your preferences before adding a résumé.")
        await db.execute(
            insert(Upload)
            .values(
                id=x_upload_id, profile_id=profile.id, filename=filename, digest=digest
            )
            .on_conflict_do_nothing()
        )
    async with db.begin():
        profile = await lock_profile(db, user.user_id)
        require_active(profile)
        attempt = await db.get(Upload, x_upload_id)
        if not attempt or (attempt.profile_id, attempt.digest, attempt.filename) != (
            profile.id,
            digest,
            filename,
        ):
            raise HTTPException(409, "Choose the file again to start a new upload.")
        if profile.resume_id == attempt.id:
            return await view(db, profile)
        if profile.resume_id != x_previous_resume:
            raise HTTPException(
                409, "Your résumé changed. Refresh before replacing it."
            )
        await run_in_threadpool(
            client.put_object,
            Bucket=bucket,
            Key=attempt.key,
            Body=body,
            ContentType=media_type,
        )
        stored = await run_in_threadpool(
            client.head_object, Bucket=bucket, Key=attempt.key
        )
        if stored["ContentLength"] != len(body):
            raise HTTPException(503, "Upload verification failed. Please retry.")
        profile.resume_id = attempt.id
        profile.completed_at = profile.completed_at or datetime.now(UTC)
        return await view(db, profile)


@router.post("/internal/webhooks/clerk")
async def receive_event(
    request: Request,
    event: ClerkUserEvent,
    token: Annotated[dict, Depends(claims)],
    db: Database,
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
    async with db.begin():
        profile = await lock_profile(db, data.id)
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
