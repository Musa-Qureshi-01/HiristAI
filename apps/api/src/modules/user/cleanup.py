"""Remove abandoned and superseded private files. Run periodically from apps/api."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from hiristai_database.engine import application_engine
from hiristai_database.models import Upload
from hiristai_database.repositories import cleanup_candidates, lock_cleanup_attempt
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import database_url, required
from .resumes import storage_client


@dataclass(frozen=True)
class CleanupResult:
    removed: int
    failures: int


def clean(engine, storage, bucket) -> CleanupResult:
    cutoff = datetime.now(UTC) - timedelta(hours=1)
    removed = failures = 0
    after = None
    # Lock the owner first, matching upload finalization's lock order.
    while True:
        with Session(engine) as db, db.begin():
            after = lock_cleanup_attempt(db, cutoff, after)
            if after is None:
                return CleanupResult(removed, failures)
            # Read again under the owner's lock in case an upload was renewed
            # between the first statement's snapshot and lock acquisition.
            attempt = db.scalar(cleanup_candidates(cutoff).where(Upload.id == after.id))
            if attempt is None:
                continue
            try:
                storage.delete_object(Bucket=bucket, Key=attempt.key)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "NoSuchKey":
                    failures += 1
                    continue
            except BotoCoreError:
                failures += 1
                continue
            db.delete(attempt)
        removed += 1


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
                result = clean(engine, storage, bucket)
                report.update(removed=result.removed, failures=result.failures)
            finally:
                storage.close()
        finally:
            engine.dispose()
    except (RuntimeError, BotoCoreError, ClientError, SQLAlchemyError) as exc:
        report["failures"] += 1
        report["error"] = type(exc).__name__
    print(json.dumps(report))
    return int(report["failures"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
