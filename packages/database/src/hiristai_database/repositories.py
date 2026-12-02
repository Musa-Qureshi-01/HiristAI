from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import Profile, Upload


def profile_for_read(clerk_id: str):
    return (
        select(Profile).where(Profile.clerk_id == clerk_id).with_for_update(read=True)
    )


def lock_profile(db: Session, clerk_id: str) -> Profile:
    db.execute(
        insert(Profile)
        .values(clerk_id=clerk_id)
        .on_conflict_do_nothing(index_elements=["clerk_id"])
    )
    query = select(Profile).where(Profile.clerk_id == clerk_id).with_for_update()
    return db.scalars(query.execution_options(populate_existing=True)).one()


def reserve_upload(db: Session, upload_id, profile_id, filename, digest):
    db.execute(
        insert(Upload)
        .values(id=upload_id, profile_id=profile_id, filename=filename, digest=digest)
        .on_conflict_do_nothing()
    )


def lock_cleanup_profile(db: Session, cutoff):
    return db.scalar(
        select(Profile)
        .join(Upload, Upload.profile_id == Profile.id)
        .where(
            Upload.created_at < cutoff, Profile.resume_id.is_distinct_from(Upload.id)
        )
        .limit(1)
        .with_for_update(of=Profile, skip_locked=True)
    )


def cleanup_attempts(db: Session, profile: Profile, cutoff):
    return db.scalars(
        select(Upload)
        .where(
            Upload.profile_id == profile.id,
            Upload.created_at < cutoff,
            Upload.id.is_distinct_from(profile.resume_id),
        )
        .limit(50)
    )
