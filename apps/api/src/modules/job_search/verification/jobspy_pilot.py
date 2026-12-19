"""Store offline verification results and select an Apply path atomically."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from hiristai_database.jobspy_models import (
    JobSpyApplyPath,
    JobSpyBoardState,
    JobSpyObservation,
    JobSpyOpening,
    JobSpyPilotRun,
    JobSpyVerificationCheck,
    JobSpyVerificationEpoch,
)
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import aliased

from ..providers.contracts import RawJobPosting
from .jobspy_evidence import OpeningIdentity, Verification, verify_fixture

FRESHNESS = timedelta(hours=24)
TICKET_LIFETIME = timedelta(minutes=2)
MAX_PATH_FAILURES = 3


def _fresh(value: datetime | None, now: datetime) -> bool:
    return value is not None and now < value.replace(tzinfo=value.tzinfo or UTC) + FRESHNESS


@dataclass(frozen=True)
class VerificationTicket:
    id: UUID
    observation_id: UUID
    board: str
    source_run_id: UUID
    configuration_version: int
    base_revision: int
    expires_at: datetime
    posting: RawJobPosting


class JobSpyPilotVerification:
    def __init__(self, sessions, *, clock=None):
        self.sessions = sessions
        self.clock = clock or (lambda: datetime.now(UTC))

    def begin(self, observation_id: UUID) -> VerificationTicket | None:
        with self.sessions() as db:
            epoch = db.get(JobSpyVerificationEpoch, 1)
            row = db.get(JobSpyObservation, observation_id)
            if epoch is None or row is None:
                return None
            state = db.get(JobSpyBoardState, row.board)
            run = db.get(JobSpyPilotRun, row.last_run_id)
            if not state.offline_enabled or run.configuration_version != state.configuration_version:
                return None
            return VerificationTicket(
                uuid4(), row.id, row.board, run.id, state.configuration_version,
                epoch.revision, self.clock() + TICKET_LIFETIME,
                RawJobPosting.model_validate(row.payload),
            )

    def check_fixture(self, observation_id: UUID, **pages) -> UUID | None:
        ticket = self.begin(observation_id)
        if ticket is None:
            return None
        evidence = verify_fixture(ticket.board, ticket.posting, **pages)
        return self.finish(ticket, evidence)

    def finish(self, ticket: VerificationTicket, result: Verification) -> UUID | None:
        with self.sessions.begin() as db:
            state = db.scalar(update(JobSpyBoardState).where(
                JobSpyBoardState.board == ticket.board,
                JobSpyBoardState.offline_enabled.is_(True),
                JobSpyBoardState.configuration_version == ticket.configuration_version,
            ).values(configuration_version=ticket.configuration_version).returning(JobSpyBoardState))
            if state is None:
                return None
            epoch = db.scalar(update(JobSpyVerificationEpoch).where(
                JobSpyVerificationEpoch.id == 1
            ).values(revision=JobSpyVerificationEpoch.revision).returning(JobSpyVerificationEpoch))
            now = self.clock()
            if epoch is None or now >= ticket.expires_at:
                return None
            row = db.get(JobSpyObservation, ticket.observation_id)
            if row is None or row.board != ticket.board or row.last_run_id != ticket.source_run_id:
                return None
            previous = db.scalar(select(JobSpyVerificationCheck).where(
                JobSpyVerificationCheck.observation_id == row.id,
            ).order_by(JobSpyVerificationCheck.revision.desc()).limit(1))
            if previous and (previous.revision > ticket.base_revision or previous.id == ticket.id):
                return None
            bound_id = db.scalar(select(JobSpyVerificationCheck.opening_id).where(
                JobSpyVerificationCheck.observation_id == row.id,
                JobSpyVerificationCheck.opening_id.is_not(None),
            ).order_by(JobSpyVerificationCheck.revision.desc()).limit(1))
            opening, match = _resolve_opening(db, bound_id, result.identity)
            if opening and opening.revision > ticket.base_revision:
                return None
            if match == "identity_changed":
                result = Verification("expired", "opening_identity_changed")
            epoch.revision += 1
            path = None
            if opening is not None:
                if match in {"new", "ambiguous_identity_new"}:
                    db.add(opening)
                    db.flush()
                elif result.identity is not None and not opening.requisition_id:
                    opening.requisition_id = result.identity.requisition_id
                opening.revision = epoch.revision
                path = _update_paths(db, opening, row, result, now)
            db.add(JobSpyVerificationCheck(
                id=ticket.id, opening_id=opening.id if opening else None,
                observation_id=row.id, source_run_id=row.last_run_id, path_id=path.id if path else None,
                revision=epoch.revision, checked_at=now, listing_status=result.listing_status,
                evidence={
                    "listing_reason": result.listing_reason,
                    "path_reason": path.reason if path else result.path_reason,
                    "path_status": path.status if path else result.path_status,
                    "match": match,
                    "employer_url": result.identity.url if result.identity else None,
                    "employer_requisition": result.identity.requisition_id if result.identity else None,
                    "destination_hosts": list(result.destination_hosts),
                    "verified_posting": (
                        row.payload if result.listing_status == "verified" and opening else None
                    ),
                },
            ))
            return opening.id if opening else None


def _match(opening: JobSpyOpening, identity: OpeningIdentity) -> str | None:
    if (opening.employer_host, opening.employer_key, opening.title_key, opening.geography) != (
        identity.host, identity.employer, identity.title, identity.geography
    ):
        return None
    if opening.requisition_id and identity.requisition_id:
        return "employer_requisition" if opening.requisition_id == identity.requisition_id else None
    return "employer_url" if identity.url and opening.employer_url == identity.url else None


def _resolve_opening(db, bound_id, identity):
    if bound_id is not None:
        opening = db.get(JobSpyOpening, bound_id)
        if identity is None:
            return opening, "existing"
        if identity.host:
            return opening, _match(opening, identity) or "identity_changed"
        if (
            not opening.employer_host and opening.employer_key == identity.employer
            and opening.title_key == identity.title and opening.geography == identity.geography
        ):
            return opening, "existing"
        return opening, "identity_changed"
    if identity is None:
        return None, "unverified"
    match_status = "new"
    if identity.host and identity.url:
        criteria = [JobSpyOpening.employer_url == identity.url]
        if identity.requisition_id:
            criteria.append(JobSpyOpening.requisition_id == identity.requisition_id)
        candidates = [
            (opening, match)
            for opening in db.scalars(select(JobSpyOpening).where(
                JobSpyOpening.employer_host == identity.host, or_(*criteria),
            ))
            if (match := _match(opening, identity))
        ]
        if len(candidates) == 1:
            return candidates[0]
        if candidates:
            match_status = "ambiguous_identity_new"
    return JobSpyOpening(
        id=uuid4(), employer_host=identity.host, employer_key=identity.employer,
        title_key=identity.title, geography=identity.geography, employer_url=identity.url,
        requisition_id=identity.requisition_id, revision=0,
    ), match_status


def _update_paths(db, opening, row, result: Verification, now: datetime):
    paths = list(db.scalars(select(JobSpyApplyPath).where(JobSpyApplyPath.opening_id == opening.id)))
    current = next((path for path in paths if path.id == opening.selected_path_id), None)
    owned = [path for path in paths if path.observation_id == row.id]
    candidate = next((path for path in owned if path.url == result.apply_url), None)
    if result.listing_status == "expired" or (result.path_status == "failed" and not result.apply_url):
        for path in owned:
            path.status = "failed"
            path.reason = result.listing_reason if result.listing_status == "expired" else result.path_reason
            path.last_seen_at = now
    if result.apply_url and result.label:
        if candidate is None:
            candidate = JobSpyApplyPath(
                id=uuid4(), opening_id=opening.id, observation_id=row.id, url=result.apply_url,
                failures=0, first_seen_at=now,
            )
            paths.append(candidate)
            db.add(candidate)
        candidate.last_seen_at = now
        candidate.destination_label = result.label
        candidate.reason = result.path_reason
        candidate.status = result.path_status
        if candidate.status == "verified":
            candidate.verified_at = now
            candidate.failures = 0
            for path in owned:
                if path != candidate:
                    path.status = "retired"
                    path.reason = "apply_link_replaced"
        elif candidate.status == "temporarily_failed":
            candidate.failures += 1
            if candidate.failures >= MAX_PATH_FAILURES:
                candidate.status = "failed"
                candidate.reason = "retry_exhausted"
    if current is None or current.status not in {"verified", "temporarily_failed"} or not _fresh(
        current.verified_at, now,
    ):
        eligible = [p for p in paths if p.status == "verified" and _fresh(p.verified_at, now)]
        current = max(eligible, key=lambda p: (p.verified_at.timestamp(), str(p.id)), default=None)
    opening.selected_path_id = current.id if current else None
    if current and opening.published_at is None:
        opening.published_at = now
    return candidate


def offline_detail(db, opening_id: UUID, *, now: datetime):
    """Projection for an isolated fixture database. The production router never calls it."""
    opening = db.get(JobSpyOpening, opening_id)
    if opening is None or opening.published_at is None:
        return None
    checks = JobSpyVerificationCheck
    latest = select(
        checks.observation_id, func.max(checks.revision).label("revision"),
    ).where(checks.opening_id == opening_id).group_by(checks.observation_id).subquery()
    good = select(checks.observation_id, func.max(checks.revision).label("revision")).where(
        checks.opening_id == opening_id, checks.listing_status == "verified",
    ).group_by(checks.observation_id).subquery()
    verified_check = aliased(checks)
    rows = list(db.execute(
        select(JobSpyObservation, verified_check)
        .join(latest, latest.c.observation_id == JobSpyObservation.id)
        .join(checks, checks.revision == latest.c.revision)
        .join(good, good.c.observation_id == JobSpyObservation.id)
        .join(verified_check, verified_check.revision == good.c.revision)
        .where(checks.listing_status.in_(("verified", "temporarily_failed")))
        .order_by(verified_check.checked_at.desc(), JobSpyObservation.id)
    ))
    fresh = [(row, check) for row, check in rows if _fresh(check.checked_at, now)]
    if not fresh:
        return None
    path = db.get(JobSpyApplyPath, opening.selected_path_id) if opening.selected_path_id else None
    if (
        path and path.opening_id == opening.id and path.status in {"verified", "temporarily_failed"}
        and _fresh(path.verified_at, now) and any(row.id == path.observation_id for row, _ in fresh)
    ):
        selected = db.get(JobSpyObservation, path.observation_id)
        return opening, fresh[0], (path, selected)
    return opening, fresh[0], None
