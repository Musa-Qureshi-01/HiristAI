import json
import os
from datetime import UTC, datetime

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from .config import database_url, required
from .engine import application_engine
from .models import Profile, Upload
from .storage import create_storage_client


def database_usage(engine):
    with engine.connect() as connection:
        database_bytes = connection.scalar(
            select(func.pg_database_size(func.current_database()))
        )
        active, pending = connection.execute(
            select(
                func.count().filter(Profile.resume_id == Upload.id),
                func.count().filter(Profile.resume_id.is_distinct_from(Upload.id)),
            )
            .select_from(Upload)
            .join(Profile, Upload.profile_id == Profile.id)
        ).one()
    return {
        **size_report(database_bytes, 1_000_000_000),
        "active_uploads": active,
        "pending_uploads": pending,
    }


def bucket_usage(storage, bucket):
    count = total = 0
    for page in storage.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        if page.get("IsTruncated") and not page.get("NextContinuationToken"):
            raise RuntimeError("Storage listing ended without a continuation token.")
        for item in page.get("Contents", ()):
            count += 1
            total += item["Size"]
    return {"objects": count, **size_report(total, 5_000_000_000)}


def size_report(total, budget):
    ratio = total / budget
    return {
        "bytes": total,
        "gb": total / 10**9,
        "gib": total / 2**30,
        "budget_bytes": budget,
        "status": "urgent" if ratio >= 0.9 else "warning" if ratio >= 0.8 else "ok",
    }


def report_usage(settings):
    report = {
        "timestamp": datetime.now(UTC).isoformat(),
        "scope": "selected database and bucket",
        "branch": settings.get("NEON_BRANCH_ID"),
        "bucket": settings.get("RESUME_BUCKET"),
    }
    try:
        url = database_url(settings)
        report.update(database=url.database, database_host=url.host)
        engine = application_engine(url)
        try:
            report["postgres"] = database_usage(engine)
        finally:
            engine.dispose()
    except (RuntimeError, SQLAlchemyError):
        report["postgres"] = {"status": "unknown"}
    try:
        bucket = required(settings, "RESUME_BUCKET")
        storage = create_storage_client(settings)
        try:
            report["storage"] = bucket_usage(storage, bucket)
        finally:
            storage.close()
    except (RuntimeError, BotoCoreError, ClientError):
        report["storage"] = {"status": "unknown"}
    return report


def main():
    report = report_usage(os.environ)
    print(json.dumps(report))
    return int(
        any(report[part]["status"] == "unknown" for part in ("postgres", "storage"))
    )


if __name__ == "__main__":
    raise SystemExit(main())
