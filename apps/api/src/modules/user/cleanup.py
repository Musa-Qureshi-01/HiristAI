"""Remove abandoned and superseded private files. Run periodically from apps/api."""

import json
from datetime import UTC, datetime, timedelta

from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from hiristai_database.engine import application_engine
from hiristai_database.repositories import cleanup_attempts, lock_cleanup_profile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import database_url, required
from .resumes import storage_client


def clean(engine, storage, bucket):
    cutoff = datetime.now(UTC) - timedelta(hours=1)
    removed = 0
    # Lock the owner first, matching upload finalization's lock order.
    while True:
        with Session(engine) as db, db.begin():
            profile = lock_cleanup_profile(db, cutoff)
            if profile is None:
                return removed
            attempts = cleanup_attempts(db, profile, cutoff).all()
            for attempt in attempts:
                try:
                    storage.delete_object(Bucket=bucket, Key=attempt.key)
                except ClientError as exc:
                    if exc.response["Error"]["Code"] != "NoSuchKey":
                        raise
                db.delete(attempt)
        removed += len(attempts)


def main():
    load_dotenv()
    report = {
        "task": "resume_cleanup",
        "timestamp": datetime.now(UTC).isoformat(),
        "failures": 0,
    }
    try:
        bucket = required("RESUME_BUCKET")
        engine = application_engine(database_url())
        try:
            storage = storage_client()
            try:
                report["removed"] = clean(engine, storage, bucket)
            finally:
                storage.close()
        finally:
            engine.dispose()
    except (RuntimeError, BotoCoreError, ClientError, SQLAlchemyError) as exc:
        report.update(failures=1, error=type(exc).__name__)
    print(json.dumps(report))
    return report["failures"]


if __name__ == "__main__":
    raise SystemExit(main())
