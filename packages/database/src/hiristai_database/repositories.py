from sqlalchemy import or_, select, tuple_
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
    inserted = db.scalar(
        insert(Upload)
        .values(id=upload_id, profile_id=profile_id, filename=filename, digest=digest)
        .on_conflict_do_nothing()
        .returning(Upload.id)
    )
    return inserted is not None


def cleanup_candidates(cutoff):
    # Keep keys from recently failed writes through the same grace period,
    # since an ambiguous storage timeout can leave an object behind.
    return (
        select(Upload)
        .join(Profile, Profile.id == Upload.profile_id)
        .where(
            Upload.created_at < cutoff,
            Profile.resume_id.is_distinct_from(Upload.id),
            or_(Upload.write_expires_at.is_(None), Upload.write_expires_at < cutoff),
        )
    )


def lock_cleanup_attempt(db: Session, cutoff, after):
    query = (
        cleanup_candidates(cutoff)
        .with_only_columns(Upload.created_at, Upload.id)
        .order_by(Upload.created_at, Upload.id)
        .limit(1)
        .with_for_update(of=Profile, skip_locked=True)
    )
    if after is not None:
        query = query.where(tuple_(Upload.created_at, Upload.id) > tuple_(*after))
    return db.execute(query).one_or_none()
