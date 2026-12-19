"""Own the staging transaction for one offline JobSpy board at a time."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from hiristai_database.jobspy_models import (
    JobSpyBoardState,
    JobSpyFeedCheckpoint,
    JobSpyObservation,
    JobSpyPilotRun,
)
from sqlalchemy import select, update

from ..providers.contracts import ProviderFetchResult
from ..providers.jobspy_provider import (
    FEED_BOARDS,
    PILOT_BOARDS,
    PILOT_RESULT_LIMIT,
    PilotBoard,
    fetch_pilot_fixture,
)
from .jobspy_technical import technical_degree_requirement

LEASE = timedelta(minutes=2)
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=2))
MAX_ATTEMPTS = len(RETRY_DELAYS) + 1
TECHNICAL_SCAN = "India technical jobs"
FEED_SCAN = "India technical jobs (approved feed)"
# Indeed replays earlier result pages for an offset. Keep that work bounded.
MAX_SCAN_OFFSET = 180
DIAGNOSTIC_CODES = frozenset({
    "provider_error", "provider_blocked", "provider_warning", "malformed_response",
    "malformed_diagnostics", "result_limit_exceeded", "invalid_row",
})


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class JobSpyPilotExecution:
    def __init__(self, sessions, *, clock: Callable[[], datetime] = _now):
        self.sessions = sessions
        self.clock = clock

    @staticmethod
    def _lock(db, board: PilotBoard) -> JobSpyBoardState:
        if board not in PILOT_BOARDS:
            raise ValueError("Unsupported JobSpy pilot board.")
        # An UPDATE takes a write lock on both PostgreSQL and SQLite, including
        # when a transaction makes no state change after inspecting the row.
        state = db.scalar(
            update(JobSpyBoardState)
            .where(JobSpyBoardState.board == board)
            .values(configuration_version=JobSpyBoardState.configuration_version)
            .returning(JobSpyBoardState)
        )
        if state is None:
            raise ValueError("JobSpy pilot board state is missing. Apply the pilot migration.")
        return state

    @staticmethod
    def _release(state) -> None:
        state.active_run_id = None
        state.lease_expires_at = None

    def _cancel(self, db, state, now: datetime, reason: str) -> None:
        if state.active_run_id is not None:
            run = db.get(JobSpyPilotRun, state.active_run_id)
            run.status = "cancelled"
            run.finished_at = now
            run.evidence = {"reason": reason}
        self._release(state)

    @staticmethod
    def _retry(state, now: datetime) -> None:
        state.next_attempt_at = (
            now + RETRY_DELAYS[state.attempts - 1] if state.attempts < MAX_ATTEMPTS else None
        )

    def configure(self, board: PilotBoard, *, enabled: bool, expected_version: int) -> int | None:
        """Change offline fixture admission and invalidate all older leases."""
        with self.sessions.begin() as db:
            state = self._lock(db, board)
            if state.configuration_version != expected_version:
                return None
            self._cancel(db, state, self.clock(), "configuration_changed" if enabled else "disabled")
            state.configuration_version += 1
            state.offline_enabled = enabled
            state.attempts = 0
            state.next_attempt_at = None
            state.retry_query = None
            return state.configuration_version

    def ensure_enabled(self, board: PilotBoard) -> int:
        """Enable a board once without invalidating an already-enabled run."""
        with self.sessions.begin() as db:
            state = self._lock(db, board)
            if not state.offline_enabled:
                self._cancel(db, state, self.clock(), "configuration_changed")
                state.configuration_version += 1
                state.offline_enabled = True
                state.attempts = 0
                state.next_attempt_at = None
                state.retry_query = None
            return state.configuration_version

    def claim(
        self, board: PilotBoard, query: str, run_id: UUID, *, expected_version: int,
        recurring: bool = False,
    ) -> bool:
        query = query.strip()
        if not 1 <= len(query) <= 255:
            raise ValueError("Invalid JobSpy pilot search query.")
        with self.sessions.begin() as db:
            state = self._lock(db, board)
            now = self.clock()
            if (
                not state.offline_enabled or state.configuration_version != expected_version
                or db.get(JobSpyPilotRun, run_id) is not None
            ):
                return False
            if state.lease_expires_at is not None:
                if now < _aware(state.lease_expires_at):
                    return False
                self._cancel(db, state, now, "lease_expired")
                self._retry(state, now)
            if state.next_attempt_at is not None and now < _aware(state.next_attempt_at):
                return False
            if state.attempts >= MAX_ATTEMPTS or state.retry_query not in {None, query}:
                if not recurring:
                    return False
                # A new scheduled search can start after the board's cooldown.
                state.attempts = 0
            state.attempts += 1
            state.retry_query = query
            state.active_run_id = run_id
            state.lease_expires_at = now + LEASE
            state.next_attempt_at = None
            db.add(JobSpyPilotRun(
                id=run_id, board=board, configuration_version=state.configuration_version,
                query=query, attempt=state.attempts, status="running", started_at=now,
            ))
            return True

    def finish(
        self, board: PilotBoard, run_id: UUID, result: ProviderFetchResult, *,
        checkpoint: JobSpyFeedCheckpoint | None = None, feed_blocked: bool = False,
    ) -> bool:
        """Commit observations only while this attempt still owns the board."""
        if (
            result.provider_type != "jobspy" or result.strategy != f"jobspy:{board}"
            or not result.board_outcome
        ):
            raise ValueError("JobSpy result does not match the pilot board.")
        jobs = result.jobs
        ids = {row.external_id for row in jobs}
        if len(jobs) > PILOT_RESULT_LIMIT or len(ids) != len(jobs) or any(
            row.raw_metadata.get("site") != board or not 1 <= len(row.external_id) <= 255
            for row in jobs
        ):
            raise ValueError("Invalid JobSpy pilot observations.")
        with self.sessions.begin() as db:
            state = self._lock(db, board)
            now = self.clock()
            if (
                not state.offline_enabled or state.active_run_id != run_id
                or state.lease_expires_at is None or now >= _aware(state.lease_expires_at)
            ):
                return False
            run = db.get(JobSpyPilotRun, run_id)
            if run.status != "running" or run.configuration_version != state.configuration_version:
                return False
            observed = {
                row.external_id: row for row in db.scalars(
                    select(JobSpyObservation).where(
                        JobSpyObservation.board == board, JobSpyObservation.external_id.in_(ids),
                    )
                )
            }
            for row in jobs:
                observation = observed.get(row.external_id)
                if observation is None:
                    observation = JobSpyObservation(
                        board=board, external_id=row.external_id, first_seen_at=now,
                    )
                    db.add(observation)
                observation.last_seen_at = now
                observation.last_run_id = run_id
                observation.payload = row.model_dump(mode="json")
            run.status = result.board_outcome
            run.finished_at = now
            run.evidence = {
                "observed_ids": sorted(ids),
                "new_observations": len(ids) - len(observed),
                "diagnostics": sorted(set(result.warnings) & DIAGNOSTIC_CODES),
                "provider": result.diagnostics,
            }
            if checkpoint is not None:
                db.merge(checkpoint)
            if result.board_outcome in {"success", "empty"}:
                state.attempts = 0
                state.retry_query = None
                state.next_attempt_at = None
            else:
                self._retry(state, now)
                if feed_blocked:
                    state.next_attempt_at = now + timedelta(hours=6)
                run.evidence = {**run.evidence, "retry_exhausted": state.next_attempt_at is None}
            self._release(state)
            return True

    def run_fixture(
        self, board: PilotBoard, query: str, run_id: UUID, *, expected_version: int, fixture_scrape
    ) -> str:
        if not self.claim(board, query, run_id, expected_version=expected_version):
            return "not_claimed"
        result = fetch_pilot_fixture(board, query, fixture_scrape=fixture_scrape)
        if not self.finish(board, run_id, result):
            return "stale"
        return result.board_outcome or "failed"

    def run_live(
        self, board: PilotBoard, query: str | None, run_id: UUID, *, expected_version: int,
        config: dict, recurring: bool = False,
    ) -> str:
        """Run one enabled board through the real JobSpy adapter."""
        if board in FEED_BOARDS:
            endpoint = config.get("feed_url")
            if not endpoint or query is not None:
                return "feed_required"
            return self._run_feed(board, endpoint, run_id, expected_version=expected_version, recurring=recurring)
        run_query = query if query is not None else TECHNICAL_SCAN
        if not self.claim(
            board, run_query, run_id, expected_version=expected_version, recurring=recurring,
        ):
            return "not_claimed"
        from ..providers.jobspy_provider import JobSpyProvider

        options = {**config, "sites": [board], "results_wanted": PILOT_RESULT_LIMIT}
        if query is None:
            offset = self._technical_offset(board, expected_version)
            # Naukri needs a detail request per listing for degree evidence.
            batch_size = 5 if board == "naukri" else PILOT_RESULT_LIMIT
            result = JobSpyProvider().fetch_jobs("", config={
                **options, "offset": offset, "results_wanted": batch_size,
                "fetch_description": board == "naukri",
            })
            self._filter_technical_batch(result, offset, batch_size)
        else:
            result = JobSpyProvider().fetch_jobs(query, config=options)
        if not self.finish(board, run_id, result):
            return "stale"
        return result.board_outcome or "failed"

    def _run_feed(self, board, endpoint, run_id, *, expected_version, recurring):
        from ..providers.jobspy_feed import fetch_feed_page

        if not self.claim(
            board, FEED_SCAN, run_id, expected_version=expected_version, recurring=recurring,
        ):
            return "not_claimed"
        feed_key = sha256(endpoint.encode()).hexdigest()
        with self.sessions() as db:
            saved = db.get(JobSpyFeedCheckpoint, board)
            if saved and saved.feed_key == feed_key and saved.configuration_version == expected_version:
                cursor, recent = saved.cursor, saved.recent_cursors
            else:
                cursor, recent = None, []
        result, next_cursor = fetch_feed_page(board, endpoint, cursor)
        self._select_technical_jobs(result)
        checkpoint = None
        if result.board_outcome in {"success", "empty", "partial"}:
            marker = sha256(next_cursor.encode()).hexdigest() if next_cursor else None
            if marker and marker in recent:
                result.board_outcome = "partial"
                result.diagnostics["coverage"] = "repeated_cursor"
            else:
                result.diagnostics["coverage"] = "continuing" if marker else "end_of_feed"
                checkpoint = JobSpyFeedCheckpoint(
                    board=board, feed_key=feed_key, configuration_version=expected_version,
                    cursor=next_cursor, recent_cursors=[*recent[-63:], marker] if marker else [],
                )
        else:
            result.diagnostics["coverage"] = "incomplete"
        if not self.finish(
            board, run_id, result, checkpoint=checkpoint, feed_blocked=result.board_outcome == "blocked",
        ):
            return "stale"
        return result.board_outcome

    def _technical_offset(self, board: PilotBoard, version: int) -> int:
        with self.sessions() as db:
            evidence = db.scalar(
                select(JobSpyPilotRun.evidence)
                .where(
                    JobSpyPilotRun.board == board,
                    JobSpyPilotRun.query == TECHNICAL_SCAN,
                    JobSpyPilotRun.configuration_version == version,
                    JobSpyPilotRun.status.in_(("success", "empty", "partial", "blocked", "failed", "malformed")),
                )
                .order_by(JobSpyPilotRun.finished_at.desc(), JobSpyPilotRun.id.desc())
                .limit(1)
            )
        offset = (evidence or {}).get("provider", {}).get("next_offset", 0)
        return offset if isinstance(offset, int) and 0 <= offset <= MAX_SCAN_OFFSET else 0

    @staticmethod
    def _filter_technical_batch(result: ProviderFetchResult, offset: int, batch_size: int) -> None:
        JobSpyPilotExecution._select_technical_jobs(result)
        raw_count = result.diagnostics.get("raw_count", 0)
        next_offset = offset
        # Invalid rows still occupy positions. Provider failures keep the same offset.
        if result.board_outcome in {"success", "empty"} or (
            result.board_outcome in {"partial", "malformed"} and result.warnings == ["invalid_row"]
        ):
            next_offset = offset + batch_size
            if raw_count < batch_size or next_offset > MAX_SCAN_OFFSET:
                next_offset = 0
        result.diagnostics.update(scan_offset=offset, next_offset=next_offset)

    @staticmethod
    def _select_technical_jobs(result: ProviderFetchResult) -> None:
        matching = {}
        for row in result.jobs:
            degree = technical_degree_requirement(row)
            if degree is not None:
                row.raw_metadata["degree_requirement"] = degree
                matching[row.external_id] = row
        result.jobs = list(matching.values())
        result.observed_ids = set(matching)
        if result.completeness == "complete":
            result.completeness = "partial"
        result.diagnostics.update(
            technical_matches=len(matching),
            degree_unknown=sum(
                row.raw_metadata["degree_requirement"] == "unknown" for row in matching.values()
            ),
        )
