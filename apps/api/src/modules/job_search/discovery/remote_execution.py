"""Durable, fixture-only remote feed page staging.

A lease fences one page attempt. Its observations, cursor and run result are
committed together. A terminal traversal never closes existing observations.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from hiristai_database.remote_feed_models import (
    RemoteFeedCheckpoint,
    RemoteFeedIndiaCheckpoint,
    RemoteFeedObservation,
    RemoteFeedRun,
    RemoteFeedSource,
)
from sqlalchemy import select, update

from ..providers.contracts import ProviderFetchResult
from ..providers.registry import (
    REMOTE_FEED_TYPES,
    get_live_remote_feed_provider,
    get_remote_feed_provider,
)
from ..providers.remote_feeds import MAX_BYTES, validate_feed_cursor, validate_feed_url
from .remote_eligibility import assess_remote_india
from .remote_release import pilot_flags

LEASE = timedelta(minutes=2)
JOBICY_CURSOR_LIFETIME = timedelta(hours=24)
PAGINATED_SOURCES = frozenset({"himalayas", "jobicy"})
PAGE_FAILURE_CODES = frozenset({
    "invalid_page", "invalid_terminal_page", "incomplete_page", "invalid_observation",
    "invalid_observed_ids", "invalid_observation_payload", "oversized_observation_payload",
})
LIVE_USE = "public_feed_candidate_display"
PUBLIC_FEED_TERMS = {
    "himalayas": "https://himalayas.app/api",
    "jobicy": "https://github.com/Jobicy/remote-jobs-api",
    "remoteok": "https://remoteok.com/api",
    "weworkremotely": "https://weworkremotely.com/remote-job-rss-feed",
}


def _now():
    return datetime.now(UTC)


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _cursor_hash(cursor):
    return sha256((cursor or "").encode("utf-8")).hexdigest()


def _retry_at(now, failures, blocked, retry_after):
    delay = timedelta(minutes=60 if blocked else min(60, 2 ** min(failures - 1, 6)))
    deadline = now + delay
    if blocked and isinstance(retry_after, str) and 0 < len(retry_after) <= 128:
        try:
            if retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 10:
                deadline = max(deadline, now + timedelta(seconds=int(retry_after)))
            else:
                date = parsedate_to_datetime(retry_after)
                if date.tzinfo:
                    deadline = max(deadline, date.astimezone(UTC))
        except (ValueError, TypeError, OverflowError):
            pass
    return deadline


@dataclass(frozen=True)
class PageClaim:
    source_id: str
    configuration_version: int
    run_id: UUID
    traversal_id: UUID
    page_number: int
    cursor: str | None
    endpoint: str
    live: bool = False
    india_targeted: bool = False


@dataclass(frozen=True)
class CheckpointExpectation:
    traversal_id: UUID | None
    cursor: str | None
    pages_committed: int


def expected_checkpoint(source_id, checkpoint, now) -> CheckpointExpectation:
    """Identify the next page without allowing an old fixture to start a new traversal."""
    expired_jobicy = (
        checkpoint is not None and source_id == "jobicy" and checkpoint.completed_at is None
        and now >= _aware(checkpoint.started_at) + JOBICY_CURSOR_LIFETIME
    )
    if checkpoint is None or checkpoint.completed_at is not None or expired_jobicy:
        return CheckpointExpectation(None, None, 0)
    return CheckpointExpectation(checkpoint.traversal_id, checkpoint.cursor, checkpoint.pages_committed)


class RemoteFeedExecution:
    """Internal offline staging service. No public route or worker invokes it."""

    def __init__(self, sessions, *, clock: Callable[[], datetime] = _now):
        self.sessions = sessions
        self.clock = clock

    @staticmethod
    def _lock(db, source_id):
        if source_id not in REMOTE_FEED_TYPES:
            raise ValueError("Unsupported remote feed source.")
        # A no-op update obtains the row's write lock on PostgreSQL and SQLite.
        # Every operation that changes a checkpoint or observations holds it.
        source = db.scalar(
            update(RemoteFeedSource)
            .where(RemoteFeedSource.source_id == source_id)
            .values(configuration_version=RemoteFeedSource.configuration_version)
            .returning(RemoteFeedSource)
        )
        if source is None:
            raise ValueError("Remote feed source is missing. Apply the staging migration.")
        return source

    @staticmethod
    def _release(source):
        source.active_run_id = None
        source.lease_expires_at = None

    def _cancel(self, db, source, now, reason):
        if source.active_run_id is not None:
            run = db.get(RemoteFeedRun, source.active_run_id)
            if run is not None and run.status == "running":
                run.status = "cancelled"
                run.finished_at = now
                run.evidence = {"reason": reason}
        self._release(source)

    @staticmethod
    def _new_traversal(db, source, checkpoint, now, *, india_targeted=False):
        if checkpoint is None:
            model = RemoteFeedIndiaCheckpoint if india_targeted else RemoteFeedCheckpoint
            checkpoint = model(source_id=source.source_id)
            db.add(checkpoint)
        checkpoint.configuration_version = source.configuration_version
        checkpoint.traversal_id = uuid4()
        checkpoint.cursor = None
        checkpoint.pages_committed = 0
        checkpoint.started_at = now
        checkpoint.completed_at = None
        return checkpoint

    def configure(self, source_id, *, enabled: bool, expected_version: int) -> int | None:
        """Enable offline fixtures only; fence old claims without discarding progress."""
        if type(enabled) is not bool:
            raise ValueError("Offline admission must be a boolean.")
        with self.sessions.begin() as db:
            source = self._lock(db, source_id)
            if source.configuration_version != expected_version:
                return None
            if source.offline_enabled == enabled:
                return source.configuration_version
            self._cancel(db, source, self.clock(), "offline_admission_changed")
            source.configuration_version += 1
            source.offline_enabled = enabled
            checkpoint = db.get(RemoteFeedCheckpoint, source_id)
            if checkpoint is not None:
                checkpoint.configuration_version = source.configuration_version
            return source.configuration_version

    def restart_traversal(self, source_id, *, expected_version: int) -> bool:
        """Discard only the continuation after explicit offline recovery.

        Observations and run history are retained. An existing cooldown still
        applies; a new traversal cannot bypass it.
        """
        with self.sessions.begin() as db:
            source = self._lock(db, source_id)
            if source.configuration_version != expected_version or not source.offline_enabled:
                return False
            now = self.clock()
            if source.active_run_id is not None:
                if source.lease_expires_at and now < _aware(source.lease_expires_at):
                    return False
                self._cancel(db, source, now, "lease_expired")
            checkpoint = db.get(RemoteFeedCheckpoint, source_id)
            if checkpoint is not None:
                earliest = _aware(checkpoint.started_at) + timedelta(minutes=source.min_poll_minutes)
                if source.next_attempt_at is not None:
                    earliest = max(earliest, _aware(source.next_attempt_at))
                source.next_attempt_at = max(now, earliest)
            self._new_traversal(db, source, checkpoint, now)
            return True

    def claim(self, source_id, run_id: UUID, *, expected_version: int,
              checkpoint_expectation: CheckpointExpectation | None = None, live: bool = False,
              india_targeted: bool = False) -> PageClaim | None:
        if india_targeted and (not live or source_id not in PAGINATED_SOURCES):
            raise ValueError("India-targeted collection requires a supported live source.")
        adapter = get_remote_feed_provider(source_id)
        with self.sessions.begin() as db:
            source = self._lock(db, source_id)
            admitted = (source.permission_metadata.get("approved_use") == LIVE_USE
                        if live else source.offline_enabled)
            if (not admitted or source.configuration_version != expected_version
                    or db.get(RemoteFeedRun, run_id) is not None):
                return None
            expected_use = LIVE_USE if live else "offline_fixture_only"
            if source.endpoint != adapter.endpoint or source.permission_metadata.get("approved_use") != expected_use:
                raise ValueError("Remote feed source configuration is not approved for this collection mode.")
            now = self.clock()
            if source.active_run_id is not None:
                if source.lease_expires_at is not None and now < _aware(source.lease_expires_at):
                    return None
                self._cancel(db, source, now, "lease_expired")
            if source.next_attempt_at is not None and now < _aware(source.next_attempt_at):
                return None

            checkpoint_model = RemoteFeedIndiaCheckpoint if india_targeted else RemoteFeedCheckpoint
            checkpoint = db.get(checkpoint_model, source_id)
            if checkpoint is not None and checkpoint.configuration_version != expected_version:
                if not india_targeted:
                    raise ValueError("Remote feed checkpoint configuration changed.")
                checkpoint = self._new_traversal(db, source, checkpoint, now, india_targeted=True)
            current = expected_checkpoint(source_id, checkpoint, now)
            if checkpoint_expectation is not None and checkpoint_expectation != current:
                return None
            if current.traversal_id is None:
                checkpoint = self._new_traversal(db, source, checkpoint, now, india_targeted=india_targeted)

            claim = PageClaim(
                source_id, expected_version, run_id, checkpoint.traversal_id,
                checkpoint.pages_committed + 1, checkpoint.cursor, source.endpoint, live, india_targeted,
            )
            source.active_run_id = run_id
            source.lease_expires_at = now + LEASE
            db.add(RemoteFeedRun(
                id=run_id, source_id=source_id, configuration_version=expected_version,
                traversal_id=claim.traversal_id, page_number=claim.page_number,
                input_cursor_hash=_cursor_hash(claim.cursor), status="running", started_at=now,
            ))
            return claim

    @staticmethod
    def _owns(source, checkpoint, run, claim, now):
        return (
            (source.permission_metadata.get("approved_use") == LIVE_USE if claim.live else
             source.offline_enabled and source.permission_metadata.get("approved_use") == "offline_fixture_only")
            and source.configuration_version == claim.configuration_version
            and source.endpoint == claim.endpoint and source.active_run_id == claim.run_id
            and source.lease_expires_at is not None and now < _aware(source.lease_expires_at)
            and checkpoint is not None and checkpoint.configuration_version == claim.configuration_version
            and checkpoint.traversal_id == claim.traversal_id and checkpoint.completed_at is None
            and checkpoint.pages_committed + 1 == claim.page_number and checkpoint.cursor == claim.cursor
            and run is not None and run.status == "running"
            and run.source_id == claim.source_id and run.configuration_version == claim.configuration_version
            and run.traversal_id == claim.traversal_id and run.page_number == claim.page_number
            and run.input_cursor_hash == _cursor_hash(claim.cursor)
        )

    @staticmethod
    def _validate_page(source, result):
        """Only a clean, single-page fixture response can advance a checkpoint."""
        adapter = get_remote_feed_provider(source.source_id)
        diagnostics = result.diagnostics
        terminal = diagnostics.get("traversal_complete")
        cursor = validate_feed_cursor(diagnostics.get("next_cursor"))
        if (result.provider_type != source.source_id or result.strategy != f"remote_feed:{source.source_id}"
                or result.completeness != "partial" or result.pages_read != 1
                or type(terminal) is not bool or "next_cursor" not in diagnostics
                or len(result.jobs) > adapter.page_size):
            raise ValueError("invalid_page")
        if terminal:
            if cursor is not None or result.warnings or result.board_outcome != ("success" if result.jobs else "empty"):
                raise ValueError("invalid_terminal_page")
        elif (source.source_id not in PAGINATED_SOURCES or cursor is None or not result.jobs
                or result.warnings != ["page_limit_reached"] or result.board_outcome != "partial"):
            raise ValueError("incomplete_page")
        payloads = {}
        source_host = urlsplit(source.endpoint).hostname
        if source_host is None:
            raise ValueError("invalid_page")
        for posting in result.jobs:
            metadata = posting.raw_metadata
            external_id = posting.external_id
            if (not 1 <= len(external_id) <= 255 or not external_id.strip() or external_id in payloads
                    or not posting.title.strip() or not posting.company_name.strip()
                    or not 0 < len(posting.source_url) <= 1024
                    or metadata.get("site") != source.source_id
                    or metadata.get("application_verification") != "unverified"
                    or metadata.get("apply_policy") != source.permission_metadata.get("apply_policy")):
                raise ValueError("invalid_observation")
            validate_feed_url(posting.source_url, hosts=frozenset({source_host, f"www.{source_host}"}))
            if posting.apply_url is not None:
                validate_feed_url(posting.apply_url)
            if source.source_id == "himalayas" and posting.apply_url != posting.source_url:
                raise ValueError("invalid_observation")
            if source.source_id in {"jobicy", "weworkremotely"} and posting.apply_url is not None:
                raise ValueError("invalid_observation")
            payloads[external_id] = posting.model_dump(mode="json")
        if result.observed_ids != set(payloads):
            raise ValueError("invalid_observed_ids")
        raw_count = diagnostics.get("raw_count")
        if type(raw_count) is not int or not len(payloads) <= raw_count <= adapter.page_size:
            raise ValueError("invalid_page")
        try:
            encoded = json.dumps(payloads, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError):
            raise ValueError("invalid_observation_payload") from None
        if len(encoded) > MAX_BYTES:
            raise ValueError("oversized_observation_payload")
        return payloads, cursor, terminal

    def _failure(self, source, run, now, result, reason, *, blocked=False):
        source.consecutive_failures += 1
        source.next_attempt_at = _retry_at(
            now, source.consecutive_failures, blocked, result.diagnostics.get("retry_after"),
        )
        source.last_outcome = "blocked" if blocked else "failed"
        run.status = source.last_outcome
        run.finished_at = now
        run.evidence = {"reason": reason, "retry_at": source.next_attempt_at.isoformat()}
        self._release(source)
        return run.status

    def finish(self, claim: PageClaim, result: ProviderFetchResult) -> str:
        """Commit a valid page and its cursor, or record a retry without writes."""
        with self.sessions.begin() as db:
            source = self._lock(db, claim.source_id)
            checkpoint_model = RemoteFeedIndiaCheckpoint if claim.india_targeted else RemoteFeedCheckpoint
            checkpoint = db.get(checkpoint_model, claim.source_id)
            run = db.get(RemoteFeedRun, claim.run_id)
            now = self.clock()
            if not self._owns(source, checkpoint, run, claim, now):
                return "stale"

            if result.provider_type == claim.source_id and result.board_outcome == "blocked":
                return self._failure(source, run, now, result, "provider_blocked", blocked=True)
            try:
                payloads, cursor, terminal = self._validate_page(source, result)
            except (ValueError, TypeError) as exc:
                reason = str(exc) if str(exc) in PAGE_FAILURE_CODES else "invalid_page"
                return self._failure(source, run, now, result, reason)

            if cursor is not None:
                next_hash = _cursor_hash(cursor)
                repeated = next_hash == run.input_cursor_hash or db.scalar(
                    select(RemoteFeedRun.id).where(
                        RemoteFeedRun.source_id == claim.source_id,
                        RemoteFeedRun.traversal_id == claim.traversal_id,
                        RemoteFeedRun.status == "committed",
                        RemoteFeedRun.input_cursor_hash == next_hash,
                    ).limit(1)
                ) is not None
                if repeated:
                    return self._failure(source, run, now, result, "repeated_cursor")

            existing = {}
            if payloads:
                existing = {
                    row.external_id: row
                    for row in db.scalars(select(RemoteFeedObservation).where(
                        RemoteFeedObservation.source_id == claim.source_id,
                        RemoteFeedObservation.external_id.in_(payloads),
                    ))
                }
            if not claim.india_targeted and any(row.last_traversal_id == claim.traversal_id for row in existing.values()):
                return self._failure(source, run, now, result, "repeated_listing_across_pages")

            for external_id, payload in payloads.items():
                if claim.live:
                    from ..providers.contracts import RawJobPosting

                    posting = RawJobPosting.model_validate(payload)
                    eligibility = assess_remote_india(claim.source_id, posting)
                    payload["raw_metadata"]["live_collection"] = True
                    payload["raw_metadata"]["india_eligibility"] = eligibility["status"]
                observation = existing.get(external_id)
                if observation is None:
                    observation = RemoteFeedObservation(
                        source_id=claim.source_id, external_id=external_id, first_seen_at=now,
                    )
                    db.add(observation)
                observation.last_seen_at = now
                observation.last_run_id = run.id
                observation.last_traversal_id = claim.traversal_id
                observation.payload = payload

            checkpoint.cursor = cursor
            checkpoint.pages_committed = claim.page_number
            checkpoint.completed_at = now if terminal else None
            run.status = "committed"
            run.finished_at = now
            run.evidence = {
                "live_collection": claim.live,
                "india_targeted": claim.india_targeted,
                "rows_staged": len(payloads),
                "raw_count": result.diagnostics["raw_count"],
                "traversal_complete": terminal,
                "next_cursor_hash": _cursor_hash(cursor) if cursor is not None else None,
            }
            notice = result.diagnostics.get("feed_terms_notice")
            if source.source_id == "remoteok" and isinstance(notice, str):
                run.evidence["feed_terms_notice"] = notice[:4096]
            source.last_success_at = now
            source.last_outcome = "committed"
            source.consecutive_failures = 0
            source.next_attempt_at = now + timedelta(minutes=source.min_poll_minutes) if terminal else None
            self._release(source)
            return "committed"

    def run_fixture_page(
        self, source_id, run_id: UUID, *, expected_version: int,
        fixture_transport: httpx.MockTransport,
        checkpoint_expectation: CheckpointExpectation | None = None,
    ) -> str:
        """Execute one page through M1's offline provider and atomically stage it."""
        if not isinstance(fixture_transport, httpx.MockTransport):
            raise TypeError("Remote feed transport must be an offline fixture.")
        adapter = get_remote_feed_provider(source_id, fixture_transport=fixture_transport)
        claim = self.claim(
            source_id, run_id, expected_version=expected_version,
            checkpoint_expectation=checkpoint_expectation,
        )
        if claim is None:
            return "not_claimed"
        result = adapter.fetch_jobs(claim.endpoint, config={"cursor": claim.cursor, "max_pages": 1})
        return self.finish(claim, result)

    def run_live_page(self, source_id, *, india_targeted=False) -> str:
        """Use the public feed's approved display terms and durable page lease."""
        flags = pilot_flags()
        if not flags.live_collection_requested or flags.offline_pilot_requested:
            return "disabled"
        adapter = get_live_remote_feed_provider(source_id, india_targeted=india_targeted)
        with self.sessions.begin() as db:
            source = self._lock(db, source_id)
            if source.permission_metadata.get("approved_use") != LIVE_USE:
                self._cancel(db, source, self.clock(), "live_admission_changed")
                source.configuration_version += 1
                source.offline_enabled = False
                source.permission_metadata = {**source.permission_metadata, "approved_use": LIVE_USE,
                                              "terms_reference": PUBLIC_FEED_TERMS[source_id]}
                checkpoint = db.get(RemoteFeedCheckpoint, source_id)
                if checkpoint is not None:
                    self._new_traversal(db, source, checkpoint, self.clock())
            version = source.configuration_version
        claim = self.claim(source_id, uuid4(), expected_version=version, live=True, india_targeted=india_targeted)
        if claim is None:
            return "not_claimed"
        result = adapter.fetch_jobs(claim.endpoint, config={"cursor": claim.cursor, "max_pages": 1})
        return self.finish(claim, result)

