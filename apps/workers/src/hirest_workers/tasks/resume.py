"""Dispatch and parse saved resumes. PostgreSQL owns the job lifecycle."""

import logging
import os
import re
from contextlib import closing
from datetime import UTC, datetime
from functools import cache
from pathlib import PurePath
from uuid import UUID

from botocore.exceptions import (
    ClientError,
    HTTPClientError,
)
from botocore.exceptions import (
    ConnectionError as StorageConnectionError,
)
from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from dotenv import load_dotenv
from hiristai_database.config import database_url, required
from hiristai_database.engine import application_engine, make_sessions
from hiristai_database.resume_jobs import (
    claim_resume,
    finish_resume,
    release_dispatch,
    reserve_dispatch_batch,
)
from hiristai_database.storage import create_storage_client
from kombu.exceptions import OperationalError

logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


class ParseFailure(Exception):
    def __init__(self, code: str, *, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@cache
def resume_sessions():
    # Initialize after the worker forks so children own their database connections.
    load_dotenv(".env")
    return make_sessions(application_engine(database_url(os.environ)))


@cache
def document_parser():
    from hirest_documents import DocumentParsingService

    return DocumentParsingService(enable_ocr=False)


def read_resume(key: str) -> bytes:
    try:
        with closing(create_storage_client(os.environ)) as client:
            response = client.get_object(Bucket=required(os.environ, "RESUME_BUCKET"), Key=key)
            with closing(response["Body"]) as body:
                data = body.read(MAX_UPLOAD_BYTES + 1)
    except (StorageConnectionError, HTTPClientError, OSError):
        raise ParseFailure("storage_unavailable", retryable=True) from None
    except ClientError as exc:
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        code = exc.response.get("Error", {}).get("Code")
        if (
            status in (408, 429)
            or status >= 500
            or code in ("RequestTimeout", "RequestTimeoutException", "SlowDown", "Throttling")
        ):
            raise ParseFailure("storage_unavailable", retryable=True) from None
        raise ParseFailure("file_unavailable") from None
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ParseFailure("unreadable")
    return data


def parse_content(data: bytes, filename: str) -> dict:
    from hirest_documents import DocumentParseError

    # Docling can log its input name. It only needs the file extension.
    try:
        document = document_parser().parse_bytes(
            data, filename="resume" + PurePath(filename).suffix.lower()
        )
    except DocumentParseError as exc:
        if isinstance(exc.__cause__, SoftTimeLimitExceeded):
            raise ParseFailure("parse_timeout", retryable=True) from None
        raise ParseFailure("unreadable") from None

    content = document.plain_text.replace("\x00", "").strip()
    if not re.sub(r"<!--.*?-->", "", content, flags=re.DOTALL).strip():
        raise ParseFailure("unreadable")
    return {
        "schema_version": 1,
        "content_format": document.plain_text_format,
        "content": content,
        "parser": document.parser_used,
        "page_count": document.page_count,
        "parsed_at": datetime.now(UTC).isoformat(),
    }


@shared_task(bind=True, autoretry_for=(), ignore_result=True)
def parse_resume_artifact(self, upload_id: str) -> None:
    sessions = resume_sessions()
    request_limit = (self.request.timelimit or (None, None))[0]
    hard_limit = request_limit or self.time_limit or self.app.conf.task_time_limit
    with sessions.begin() as db:
        claim = claim_resume(db, UUID(upload_id), hard_limit)
    if claim is None:
        return

    try:
        result = parse_content(read_resume(claim.key), claim.filename)
    except SoftTimeLimitExceeded:
        failure = ParseFailure("parse_timeout", retryable=True)
    except ParseFailure as exc:
        failure = exc
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        logger.error("Resume task %s failed: %s", upload_id, type(exc).__name__)
        failure = ParseFailure("parse_failed")
    else:
        clerk_id: str | None = None
        with sessions.begin() as db:
            finish_resume(db, claim, result=result)
            from hiristai_database.job_models import OutboxEvent
            from hiristai_database.models import Profile, Upload

            upload = db.get(Upload, UUID(upload_id))
            profile = db.get(Profile, upload.profile_id) if upload is not None else None
            if profile is not None:
                clerk_id = profile.clerk_id
                idem_key = f"resume.parsed:{upload_id}"
                from sqlalchemy import select

                if (
                    db.scalar(select(OutboxEvent).where(OutboxEvent.idempotency_key == idem_key))
                    is None
                ):
                    db.add(
                        OutboxEvent(
                            event_type="resume.parsed",
                            aggregate_type="profile",
                            aggregate_id=str(profile.id),
                            payload={"clerk_id": clerk_id, "upload_id": str(upload_id)},
                            idempotency_key=idem_key,
                            status="pending",
                        )
                    )
        if clerk_id is not None:
            try:
                import sys
                from pathlib import Path

                api_root = Path(__file__).resolve().parents[4] / "apps" / "api"
                if str(api_root) not in sys.path:
                    sys.path.insert(0, str(api_root))
                from src.modules.matching import repository as matching_repo
                from src.modules.matching.service import _ensure_context_version

                with sessions.begin() as db:
                    prof = matching_repo.get_profile_by_clerk_id(db, clerk_id)
                    if prof is not None:
                        _ensure_context_version(db, prof)
                        matching_repo.mark_recommendations_stale(db, prof.id)
                from hirest_workers.tasks.matching import refresh_candidate_matching

                refresh_candidate_matching.apply_async(args=(clerk_id, False), queue="matching")
            except (ImportError, OperationalError, OSError, RuntimeError) as exc:
                logger.warning("Post-parse matching trigger deferred to outbox: %s", type(exc).__name__)
        return

    with sessions.begin() as db:
        finish_resume(db, claim, error_code=failure.code, retryable=failure.retryable)


@shared_task(bind=True, autoretry_for=(), ignore_result=True)
def dispatch_pending_resumes(self) -> None:
    sessions = resume_sessions()
    with sessions.begin() as db:
        upload_ids, reservation = reserve_dispatch_batch(db, datetime.now(UTC))
    if not upload_ids:
        return

    published = 0
    try:
        with self.app.connection_for_write(
            transport_options={
                "socket_connect_timeout": 2,
                "socket_timeout": 2,
                "retry_on_timeout": False,
            }
        ) as connection:
            for upload_id in upload_ids:
                parse_resume_artifact.apply_async(
                    args=(str(upload_id),), queue="resume", connection=connection, retry=False
                )
                published += 1
    except (OperationalError, OSError):
        # A publish may have reached Redis before the error. The worker claim is idempotent.
        with sessions.begin() as db:
            release_dispatch(db, upload_ids[published:], reservation, datetime.now(UTC))
        logger.warning("Resume dispatch could not reach the broker")
