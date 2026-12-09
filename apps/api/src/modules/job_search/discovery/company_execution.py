"""Durable company crawl ownership shared by manual and worker entrypoints."""

import hashlib
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

import httpx
from hiristai_database.job_models import (
    Company,
    CompanySourceExecution,
    DiscoveryRun,
    JobSource,
)
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..providers.generic_config import GENERIC_PROVIDER
from ..providers.registry import get_company_provider
from ..security import UnsafeUrlError, validate_outbound_url
from .ai_recovery import RecoveryLimits, ai_recovery_enabled, recover
from .career_registry import ats_board, eligible_company_source
from .company_presence import extraction_evidence, persist_company_snapshot
from .normalization import canonicalize_url

DAY = timedelta(hours=24)
PUBLICATION_LEASE = timedelta(minutes=5)
EXECUTION_LEASE = timedelta(minutes=4)
MAX_ATTEMPTS = 3


def company_collection_enabled():
    return all(os.getenv(name, "").lower() in {"1", "true"} for name in (
        "JOB_SEARCH_COMPANY_DISPATCH_ENABLED", "JOB_SEARCH_COMPANY_COLLECTION_ENABLED",
    ))


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def initial_due_at(source_id: UUID, now: datetime) -> datetime:
    offset = int.from_bytes(hashlib.sha256(source_id.bytes).digest()[:8], "big") % int(DAY.total_seconds())
    return now + timedelta(seconds=offset)


@dataclass(frozen=True)
class Claim:
    source_id: UUID
    run_id: UUID
    fence: int


@dataclass(frozen=True)
class FetchInput:
    provider_type: str
    board_token: str
    config: dict
    company_name: str
    rate_limit_rpm: int = 30
    ai_recovery_allowed: bool = False


def collect_company_postings(spec: FetchInput):
    config = spec.config
    if spec.provider_type == GENERIC_PROVIDER:
        config = {**config, "rate_limit_rpm": spec.rate_limit_rpm,
                  "permit_recovery": spec.ai_recovery_allowed and ai_recovery_enabled()}
    return get_company_provider(spec.provider_type).fetch_company_jobs(spec.board_token, config=config)


class CompanyExecution:
    def __init__(self, sessions, *, enabled=company_collection_enabled, collector=collect_company_postings, clock=None):
        self.sessions = sessions
        self.enabled = enabled
        self.collector = collector
        self.clock = clock

    def _now(self, db):
        if self.clock:
            return self.clock()
        if db.get_bind().dialect.name == "postgresql":
            return db.scalar(select(func.clock_timestamp()))
        return datetime.now(UTC)

    @staticmethod
    def _lock(db, source_id):
        # Match the directory writer's lock order. The parent source also serializes
        # initial insertion when the execution row does not exist yet.
        if db.get_bind().dialect.name == "sqlite":
            # Local fixtures need a write lock because SQLite ignores FOR UPDATE.
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        company_id = db.scalar(select(JobSource.company_id).where(JobSource.id == source_id))
        company = db.scalar(select(Company).where(Company.id == company_id).with_for_update()) if company_id else None
        source = db.scalar(select(JobSource).where(JobSource.id == source_id).with_for_update())
        state = db.scalar(select(CompanySourceExecution).where(
            CompanySourceExecution.source_id == source_id,
        ).with_for_update())
        return company, source, state

    def _eligible(self, db, company, source):
        if not (
            self.enabled() and company and source and source.enabled
            and eligible_company_source(company, source, retry=True)
        ):
            return False
        general_boards = db.scalars(select(JobSource.board_token_or_url).where(
            JobSource.provider_type == source.provider_type, JobSource.source_kind == "general",
            JobSource.enabled.is_(True),
        ))
        for value in general_boards:
            legacy_board = ats_board(value)
            token = legacy_board[1] if legacy_board else value.strip().rstrip("/").split("/")[-1]
            if token.casefold() == source.board_token_or_url.casefold():
                return False
        return True

    @staticmethod
    def _release(state):
        state.claim_run_id = None
        state.lease_expires_at = None

    def _finish(self, db, state, now, status, error=None):
        run = db.get(DiscoveryRun, state.claim_run_id)
        if run is not None:
            run.status = status
            run.finished_at = now
            run.duration_ms = max(0, (now - _aware(run.started_at)).total_seconds() * 1000)
            run.error_message = error
        self._release(state)
        return run

    def _failure(self, db, source, state, now, error, *, status="failed"):
        run = self._finish(db, state, now, status, error)
        if state.attempts >= MAX_ATTEMPTS:
            state.attempts = 0
            state.next_due_at = now + DAY
        else:
            state.next_due_at = now + timedelta(minutes=2 ** (state.attempts - 1))
        if source is not None:
            source.consecutive_failures += 1
            source.health_status = "degraded"
            source.last_error = error
        return run

    def reserve(self, source_id, *, manual=False):
        with self.sessions.begin() as db:
            company, source, state = self._lock(db, source_id)
            now = self._now(db)
            eligible = self._eligible(db, company, source)
            if state is not None and state.claim_run_id is not None:
                if _aware(state.lease_expires_at) > now:
                    return None
                if not eligible or state.configuration_version != source.configuration_version:
                    self._finish(db, state, now, "cancelled", "Source or configuration no longer eligible.")
                else:
                    run = db.get(DiscoveryRun, state.claim_run_id)
                    reason = "Worker lease expired." if run and run.status == "running" else "Publication lease expired."
                    self._failure(db, source, state, now, reason)
                    return None
            if not eligible:
                if self.enabled() and source and source.source_kind == "company_career" and source.enabled:
                    if state is None:
                        state = CompanySourceExecution(source_id=source.id, configuration_version=source.configuration_version)
                        db.add(state)
                    if state.next_due_at is None or _aware(state.next_due_at) <= now:
                        state.next_due_at = now + timedelta(minutes=5)
                    state.configuration_version = source.configuration_version
                return None
            if state is None:
                state = CompanySourceExecution(
                    source_id=source.id, next_due_at=initial_due_at(source.id, now),
                    fence=0, attempts=0, configuration_version=source.configuration_version,
                )
                db.add(state)
            if state.configuration_version != source.configuration_version:
                state.configuration_version = source.configuration_version
                state.next_due_at = max(_aware(state.next_due_at), initial_due_at(source.id, now))
                state.attempts = 0
            if now < _aware(state.next_due_at) and (not manual or state.fence):
                return None
            run = DiscoveryRun(id=uuid4(), source_id=source_id, status="queued", started_at=now)
            db.add(run)
            db.flush()
            state.fence += 1
            state.attempts += 1
            state.claim_run_id = run.id
            state.lease_expires_at = now + PUBLICATION_LEASE
            return Claim(source_id, run.id, state.fence)

    @staticmethod
    def _owns(state, claim, now):
        return bool(
            state and state.claim_run_id == claim.run_id and state.fence == claim.fence
            and state.lease_expires_at and _aware(state.lease_expires_at) > now
        )

    def _begin(self, claim):
        with self.sessions.begin() as db:
            company, source, state = self._lock(db, claim.source_id)
            now = self._now(db)
            if not self._owns(state, claim, now):
                return None
            run = db.get(DiscoveryRun, claim.run_id)
            if not run or run.status != "queued":
                return None
            if not self._eligible(db, company, source) or state.configuration_version != source.configuration_version:
                self._finish(db, state, now, "cancelled", "Source or configuration no longer eligible.")
                return None
            run.status = "running"
            run.started_at = now
            state.lease_expires_at = now + EXECUTION_LEASE
            return FetchInput(source.provider_type, source.board_token_or_url, dict(source.config or {}),
                              company.name, source.rate_limit_rpm,
                              bool((source.permission_metadata or {}).get("ai_recovery_allowed")))

    def _reserve_ai(self, claim, limits, charge, model):
        with self.sessions.begin() as db:
            company, source, state = self._lock(db, claim.source_id)
            now = self._now(db)
            if (
                not self._owns(state, claim, now) or not self._eligible(db, company, source)
                or state.configuration_version != source.configuration_version
                or not ai_recovery_enabled() or not (source.permission_metadata or {}).get("ai_recovery_allowed")
            ):
                return None
            run = db.get(DiscoveryRun, claim.run_id)
            if not run or run.status != "running":
                return None
            evidence = run.extraction_evidence or {}
            attempts = evidence.get("ai_attempts", [])
            recent = db.scalars(select(DiscoveryRun.extraction_evidence).where(
                DiscoveryRun.source_id == source.id, DiscoveryRun.started_at >= now - DAY,
                DiscoveryRun.extraction_evidence.is_not(None),
            ))
            source_attempts = [item for row in recent for item in row.get("ai_attempts", [])]
            run_tokens = sum(max(a["reserved_tokens"], a.get("total_tokens", 0)) for a in attempts)
            source_tokens = sum(max(a["reserved_tokens"], a.get("total_tokens", 0)) for a in source_attempts)
            if (
                len(attempts) >= limits.run_requests or len(source_attempts) >= limits.source_requests
                or run_tokens + charge > limits.run_tokens or source_tokens + charge > limits.source_tokens
            ):
                return None
            run.extraction_evidence = {**evidence, "ai_attempts": [
                *attempts, {"reserved_tokens": charge, "model": model, "outcome": "reserved"},
            ]}
            return len(attempts)

    def _record_ai(self, claim, index, telemetry):
        # Meter already-issued requests even if the worker lost its listing-write fence.
        with self.sessions.begin() as db:
            self._lock(db, claim.source_id)
            run = db.get(DiscoveryRun, claim.run_id)
            if run:
                evidence = run.extraction_evidence or {}
                attempts = list(evidence.get("ai_attempts", []))
                if index < len(attempts):
                    attempts[index] = {**attempts[index], **telemetry}
                    run.extraction_evidence = {**evidence, "ai_attempts": attempts}

    def _finalize(self, claim, fetched=None, error=None):
        with self.sessions.begin() as db:
            company, source, state = self._lock(db, claim.source_id)
            now = self._now(db)
            if not self._owns(state, claim, now):
                return False
            run = db.get(DiscoveryRun, claim.run_id)
            if not run or run.status != "running":
                return False
            if not self._eligible(db, company, source) or state.configuration_version != source.configuration_version:
                self._finish(db, state, now, "cancelled", "Source or configuration no longer eligible.")
                return False
            if error:
                run.extraction_evidence = {**(run.extraction_evidence or {}), "state": "failed", "warnings": [error]}
                self._failure(db, source, state, now, error)
                return False
            if fetched.recovery_outcome and not ai_recovery_enabled():
                fetched = fetched.model_copy(update={
                    "jobs": [], "observed_ids": set(), "completeness": "partial", "quarantine_reason": None,
                    "recovery_outcome": {"outcome": "disabled_before_commit"},
                })
            if fetched.completeness == "failed":
                run.extraction_evidence = {**(run.extraction_evidence or {}), **extraction_evidence(fetched)}
                self._failure(db, source, state, now, "Company snapshot failed.")
                if fetched.quarantine_reason and source.provider_type == GENERIC_PROVIDER:
                    source.enabled = False
                    source.validation_state = "quarantined"
                    company.career_source_status = "quarantined"
                    company.career_validation = {
                        **(company.career_validation or {}), "state": "quarantined", "reason": fetched.quarantine_reason,
                    }
                return False
            if fetched.recovery_outcome and "proposal" in fetched.recovery_outcome:
                fetched.recovery_outcome = {
                    **fetched.recovery_outcome, "configuration_version": source.configuration_version,
                }
            persist_company_snapshot(db, company, source, run, fetched, now=now)
            db.flush()
            finished = self._now(db)
            if (
                not self._owns(state, claim, finished)
                or not self._eligible(db, company, source)
                or state.configuration_version != source.configuration_version
            ):
                db.rollback()
                return False
            if fetched.completeness != "complete":
                self._failure(db, source, state, finished, "Company snapshot incomplete.", status="partial")
                return True
            self._finish(db, state, finished, "completed")
            state.next_due_at = finished + DAY
            state.attempts = 0
            source.health_status = "healthy"
            source.consecutive_failures = 0
            source.circuit_open_until = None
            source.last_success_at = finished
            source.last_error = None
            return True

    def execute(self, claim):
        spec = self._begin(claim)
        if spec is None:
            return "not_started"
        try:
            fetched = self.collector(spec)
            if spec.ai_recovery_allowed and ai_recovery_enabled() and fetched.recovery_document:
                limits = RecoveryLimits()
                fetched = recover(
                    fetched, spec.company_name,
                    lambda charge, model: self._reserve_ai(claim, limits, charge, model),
                    lambda index, telemetry: self._record_ai(claim, index, telemetry),
                    limits=limits,
                )
            # Check posting destinations before opening the persistence transaction.
            deadline = monotonic() + 60
            vetted = []
            seen = set()
            observed = set(fetched.observed_ids or ())
            warnings = list(fetched.warnings)
            for raw in fetched.jobs if fetched.completeness != "failed" else ():
                external_id = raw.external_id.strip()
                if not 0 < len(external_id) <= 255 or external_id in seen:
                    warnings.append("Invalid or duplicate posting identity.")
                    continue
                seen.add(external_id)
                observed.add(external_id)
                if not raw.title or not raw.source_url:
                    warnings.append("Missing posting title or URL.")
                    continue
                try:
                    for url in (raw.source_url, raw.apply_url):
                        if url:
                            remaining = deadline - monotonic()
                            if remaining <= 0:
                                raise TimeoutError("Posting destination validation timed out.")
                            canonical = canonicalize_url(url)
                            if len(canonical) > 1024:
                                raise ValueError("Posting URL exceeds storage limits.")
                            validate_outbound_url(canonical, timeout=min(remaining, 5))
                except (UnsafeUrlError, ValueError):
                    warnings.append("Posting destination could not be validated.")
                    continue
                vetted.append(raw.model_copy(update={"company_name": spec.company_name, "external_id": external_id}))
            if fetched.completeness == "complete" and (not observed or len(vetted) != len(observed)):
                warnings.append("Empty or unverified snapshot cannot establish absence.")
            completeness = "partial" if warnings and fetched.completeness == "complete" else fetched.completeness
            fetched = fetched.model_copy(update={
                "jobs": vetted, "observed_ids": observed, "warnings": warnings, "completeness": completeness,
            })
        except (httpx.HTTPError, RuntimeError, TypeError, ValueError, TimeoutError, OSError) as exc:
            self._finalize(claim, error=f"Company fetch failed ({type(exc).__name__}).")
            return "failed_or_stale"
        try:
            applied = self._finalize(claim, fetched)
            if fetched.completeness == "failed":
                return "failed_or_stale"
            if not applied:
                return "stale_or_cancelled"
            return "completed" if fetched.completeness == "complete" else "partial"
        except IntegrityError:
            self._finalize(claim, error="Company persistence conflicted with another write.")
            return "failed_or_stale"

    def manual(self, source_id):
        claim = self.reserve(source_id, manual=True) if self.enabled() else None
        if claim is not None:
            self.execute(claim)
        with self.sessions.begin() as db:
            run = db.get(DiscoveryRun, claim.run_id) if claim is not None else None
            if run is None:
                now = self._now(db)
                run = DiscoveryRun(
                    source_id=source_id, status="failed", started_at=now, finished_at=now, duration_ms=0,
                    error_message="Company career collection is unavailable or already claimed.",
                )
                db.add(run)
                db.flush()
            db.expunge(run)
            return run

    def dispatch(self, publish, *, limit=25):
        if not self.enabled():
            return {"status": "disabled", "published": 0, "publish_failures": 0}
        with self.sessions.begin() as db:
            now = self._now(db)
            state = CompanySourceExecution
            ids = db.scalars(select(JobSource.id).outerjoin(state, state.source_id == JobSource.id)
                             .outerjoin(Company, Company.id == JobSource.company_id).where(
                JobSource.source_kind == "company_career",
                or_(
                    state.lease_expires_at <= now,
                    (JobSource.enabled.is_(True) & Company.enabled.is_(True)
                     & (Company.career_source_status == "ready") & (JobSource.validation_state == "validated")
                     & state.claim_run_id.is_(None)
                     & or_(state.source_id.is_(None), state.next_due_at <= now,
                           state.configuration_version != JobSource.configuration_version)),
                ),
            ).order_by(state.next_due_at.nullslast(), JobSource.id).limit(limit)).all()
        published = failures = 0
        for source_id in ids:
            claim = self.reserve(source_id)
            if claim is None:
                continue
            try:
                publish(claim)
                published += 1
            except Exception:  # noqa: BLE001 - a publisher may fail after sending; the fence resolves ambiguity.
                failures += 1
                with self.sessions.begin() as db:
                    _, _, state = self._lock(db, claim.source_id)
                    now = self._now(db)
                    if self._owns(state, claim, now):
                        run = db.get(DiscoveryRun, claim.run_id)
                        if run and run.status == "queued":
                            self._failure(db, None, state, now, "Task publication failed.")
        return {"status": "ok", "published": published, "publish_failures": failures}

    def revoke_claims(self):
        """After disabling admission, cancel durable queued and in-flight attempts."""
        if self.enabled():
            raise RuntimeError("Disable company collection before revoking claims.")
        with self.sessions.begin() as db:
            ids = db.scalars(select(CompanySourceExecution.source_id).where(
                CompanySourceExecution.claim_run_id.is_not(None),
            )).all()
        revoked = 0
        for source_id in ids:
            with self.sessions.begin() as db:
                _, _, state = self._lock(db, source_id)
                if state is not None and state.claim_run_id is not None:
                    now = self._now(db)
                    state.next_due_at = max(_aware(state.next_due_at), _aware(state.lease_expires_at))
                    self._finish(db, state, now, "cancelled", "Company collection disabled.")
                    state.fence += 1
                    state.attempts = 0
                    revoked += 1
        return revoked


def run_manual_discovery(sessions, source_id, general_runner, *, authorize_company=None):
    with sessions.begin() as db:
        source = db.get(JobSource, source_id)
        if source is None:
            return None
        if source.source_kind == "general":
            run = general_runner(db, source)
            if isinstance(run, DiscoveryRun):
                db.expunge(run)
            return run
    if authorize_company:
        authorize_company()
    return CompanyExecution(sessions).manual(source_id)
