"""Remove abandoned and superseded private files. Run periodically from apps/api."""

from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .config import database_url, required
from .models import Profile, Upload
from .resumes import storage_client


def clean(engine, storage, bucket):
    cutoff = datetime.now(UTC) - timedelta(hours=1)
    # Lock the owner first, matching upload finalization's lock order.
    while True:
        with Session(engine) as db, db.begin():
            profile = db.scalar(
                select(Profile)
                .join(Upload, Upload.profile_id == Profile.id)
                .where(
                    Upload.created_at < cutoff,
                    Profile.resume_id.is_distinct_from(Upload.id),
                )
                .limit(1)
                .with_for_update(of=Profile, skip_locked=True)
            )
            if profile is None:
                return
            attempts = db.scalars(
                select(Upload)
                .where(
                    Upload.profile_id == profile.id,
                    Upload.created_at < cutoff,
                    Upload.id.is_distinct_from(profile.resume_id),
                )
                .limit(50)
            )
            for attempt in attempts:
                storage.delete_object(Bucket=bucket, Key=attempt.key)
                db.delete(attempt)


if __name__ == "__main__":
    load_dotenv()
    clean(
        create_engine(database_url(), hide_parameters=True),
        storage_client(),
        required("RESUME_BUCKET"),
    )
