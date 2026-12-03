"""Report overdue résumé jobs independently of Beat, Redis, and the worker."""

import json
import os
from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv
from hiristai_database.config import database_url
from hiristai_database.resume_jobs import overdue_resume_jobs
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

PENDING_LIMIT = timedelta(minutes=2)


def main() -> int:
    load_dotenv(".env")
    now = datetime.now(UTC)
    try:
        url = database_url(os.environ)
    except RuntimeError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 2
    engine = create_engine(
        url, poolclass=NullPool, hide_parameters=True, connect_args={"connect_timeout": 5}
    )
    try:
        with Session(engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            count, oldest_due = overdue_resume_jobs(db, now - PENDING_LIMIT)
    except SQLAlchemyError:
        print(json.dumps({"status": "error", "error": "database_unavailable"}))
        return 2
    finally:
        engine.dispose()

    print(
        json.dumps(
            {
                "status": "overdue" if count else "ok",
                "overdue_count": count,
                "oldest_pending_seconds": int((now - oldest_due).total_seconds())
                if oldest_due
                else None,
            }
        )
    )
    return int(count > 0)


if __name__ == "__main__":
    raise SystemExit(main())
