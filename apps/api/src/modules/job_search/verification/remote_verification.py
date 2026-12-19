"""Store isolated, versioned verification and cross-source opening evidence."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from hiristai_database.remote_feed_models import (
    RemoteFeedObservation,
    RemoteFeedOpening,
    RemoteFeedRun,
    RemoteFeedSource,
    RemoteFeedVerificationCheck,
    RemoteFeedVerificationEpoch,
)
from sqlalchemy import func, or_, select, update

from ..providers.contracts import RawJobPosting
from .jobspy_evidence import _key
from .remote_evidence import EmployerIdentity, expiry_at, verify_remote_fixture

FRESHNESS = timedelta(hours=24)
TICKET_LIFETIME = timedelta(minutes=2)
BLOCK_COOLDOWN = timedelta(hours=1)
ERROR_COOLDOWN = timedelta(minutes=5)


def _now():
    return datetime.now(UTC)


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


@dataclass(frozen=True)
class VerificationTicket:
    id: UUID
    source_id: str
    observation_id: UUID
    source_run_id: UUID
    configuration_version: int
    base_revision: int
    expires_at: datetime


@dataclass(frozen=True)
class OfflineSelection:
    opening_id: UUID
    observation_id: UUID
    source_id: str
    check_id: UUID
    candidate_url: str
    attribution: str


def _latest(db, observation_id):
    return db.scalar(select(RemoteFeedVerificationCheck).where(
        RemoteFeedVerificationCheck.observation_id == observation_id,
    ).order_by(RemoteFeedVerificationCheck.revision.desc()).limit(1))


def _latest_subquery():
    checks = RemoteFeedVerificationCheck
    return select(checks.observation_id, func.max(checks.revision).label("revision")).group_by(
        checks.observation_id,
    ).subquery()


def _cooldown(db, source, latest, now, *, observation_run_id):
    checks = RemoteFeedVerificationCheck
    source_blocked = db.scalar(select(checks.id).join(
        RemoteFeedObservation, RemoteFeedObservation.id == checks.observation_id,
    ).where(
        RemoteFeedObservation.source_id == source.source_id,
        checks.listing_status == "blocked",
        checks.checked_at > now - BLOCK_COOLDOWN,
    ).limit(1))
    if source_blocked is not None:
        return True
    if latest is None:
        return False
    if latest.application_status == "blocked":
        return now < _aware(latest.checked_at) + BLOCK_COOLDOWN
    if latest.configuration_version != source.configuration_version or latest.source_run_id != observation_run_id:
        return False
    if "temporarily_failed" in {latest.listing_status, latest.application_status}:
        return now < _aware(latest.checked_at) + ERROR_COOLDOWN
    return False


def _same_opening(db, opening, identity: EmployerIdentity):
    if (opening.employer_host, opening.employer_key, opening.title_key, opening.geography_key) != (
        identity.host, identity.employer, identity.title, identity.geography,
    ):
        return False
    if opening.requisition_id and identity.requisition_id:
        return opening.requisition_id == identity.requisition_id
    if opening.employer_url == identity.url:
        return True
    # Previously proven alternate URLs remain valid identity evidence. Only
    # checks with a proven identity populate employer_url.
    return db.scalar(select(RemoteFeedVerificationCheck.id).where(
        RemoteFeedVerificationCheck.opening_id == opening.id,
        RemoteFeedVerificationCheck.employer_url == identity.url,
    ).limit(1)) is not None


def _resolve_opening(db, observation_id, identity):
    bound_id = db.scalar(select(RemoteFeedVerificationCheck.opening_id).where(
        RemoteFeedVerificationCheck.observation_id == observation_id,
        RemoteFeedVerificationCheck.opening_id.is_not(None),
    ).order_by(RemoteFeedVerificationCheck.revision.desc()).limit(1))
    bound = db.get(RemoteFeedOpening, bound_id) if bound_id is not None else None
    if identity is None:
        return bound, "retained_unproven" if bound else "unproven"
    if len(identity.employer) > 255 or len(identity.title) > 512:
        return bound, "ambiguous_identity"
    if bound is not None and not _same_opening(db, bound, identity):
        return bound, "identity_changed"

    criteria = [RemoteFeedOpening.employer_url == identity.url]
    aliases = select(RemoteFeedVerificationCheck.opening_id).where(
        RemoteFeedVerificationCheck.employer_url == identity.url,
        RemoteFeedVerificationCheck.opening_id.is_not(None),
    )
    criteria.append(RemoteFeedOpening.id.in_(aliases))
    if identity.requisition_id:
        criteria.append(RemoteFeedOpening.requisition_id == identity.requisition_id)
    candidates = [
        opening for opening in db.scalars(select(RemoteFeedOpening).where(
            RemoteFeedOpening.employer_host == identity.host,
            or_(*criteria),
        ))
        if _same_opening(db, opening, identity)
    ]
    if bound is not None and any(opening.id != bound.id for opening in candidates):
        return bound, "ambiguous_identity"
    if len(candidates) > 1:
        return bound, "ambiguous_identity"
    if bound is not None or candidates:
        opening = bound or candidates[0]
        if not opening.requisition_id:
            opening.requisition_id = identity.requisition_id
        return opening, "same_employer_opening"
    opening = RemoteFeedOpening(
        employer_host=identity.host, employer_key=identity.employer, title_key=identity.title,
        geography_key=identity.geography, employer_url=identity.url, requisition_id=identity.requisition_id,
    )
    db.add(opening)
    db.flush()
    return opening, "new_employer_opening"


class RemoteFeedVerification:
    """Only fixture pages can be inspected; no runtime routes or tasks invoke it."""

    def __init__(self, sessions, *, clock=_now):
        self.sessions = sessions
        self.clock = clock

    def begin(self, observation_id: UUID) -> VerificationTicket | None:
        with self.sessions() as db:
            epoch = db.get(RemoteFeedVerificationEpoch, 1)
            row = db.get(RemoteFeedObservation, observation_id)
            if epoch is None or row is None:
                return None
            source = db.get(RemoteFeedSource, row.source_id)
            run = db.get(RemoteFeedRun, row.last_run_id)
            now = self.clock()
            if (source is None or not source.offline_enabled or run is None or run.status != "committed"
                    or source.configuration_version != run.configuration_version):
                return None
            if _cooldown(db, source, _latest(db, row.id), now, observation_run_id=run.id):
                return None
            return VerificationTicket(
                uuid4(), source.source_id, row.id, run.id, source.configuration_version, epoch.revision,
                now + TICKET_LIFETIME,
            )

    def check_fixture(self, observation_id: UUID, **pages) -> UUID | None:
        ticket = self.begin(observation_id)
        if ticket is None:
            return None
        return self.finish_fixture(ticket, **pages)

    def finish_fixture(self, ticket: VerificationTicket, **pages) -> UUID | None:
        with self.sessions.begin() as db:
            # Same source-row lock order as M2, followed by the global opening
            # decision lock. No verification can race a new observation or disable.
            source = db.scalar(update(RemoteFeedSource).where(
                RemoteFeedSource.source_id == ticket.source_id,
                RemoteFeedSource.offline_enabled.is_(True),
                RemoteFeedSource.configuration_version == ticket.configuration_version,
            ).values(configuration_version=ticket.configuration_version).returning(RemoteFeedSource))
            if source is None:
                return None
            epoch = db.scalar(update(RemoteFeedVerificationEpoch).where(
                RemoteFeedVerificationEpoch.id == 1,
            ).values(revision=RemoteFeedVerificationEpoch.revision).returning(RemoteFeedVerificationEpoch))
            row = db.get(RemoteFeedObservation, ticket.observation_id)
            now = self.clock()
            if (epoch is None or now >= ticket.expires_at or row is None
                    or row.source_id != ticket.source_id or row.last_run_id != ticket.source_run_id):
                return None
            run = db.get(RemoteFeedRun, row.last_run_id)
            if (run is None or run.status != "committed" or run.configuration_version != ticket.configuration_version):
                return None
            previous = _latest(db, row.id)
            if previous is not None and previous.revision > ticket.base_revision:
                return None
            if db.get(RemoteFeedVerificationCheck, ticket.id) is not None:
                return None
            if _cooldown(db, source, previous, now, observation_run_id=run.id):
                return None

            posting = RawJobPosting.model_validate(row.payload)
            result = verify_remote_fixture(source.source_id, posting, now=now, **pages)
            opening, match = _resolve_opening(db, row.id, result.identity)
            identity_proven = result.identity is not None and match in {"new_employer_opening", "same_employer_opening"}
            candidate = result.candidate_url if identity_proven and result.application_status == "verified" else None
            path_status = result.application_status
            listing_status = result.listing_status
            if match in {"identity_changed", "ambiguous_identity"}:
                path_status = "ambiguous"
                listing_status = "unconfirmed"
            epoch.revision += 1
            db.add(RemoteFeedVerificationCheck(
                id=ticket.id, observation_id=row.id, source_run_id=run.id,
                configuration_version=source.configuration_version,
                revision=epoch.revision, opening_id=opening.id if opening else None, checked_at=now,
                employer_key=_key(posting.company_name)[:255], title_key=_key(posting.title)[:512],
                listing_status=listing_status, application_status=path_status,
                india_eligibility=result.eligibility["status"], role_category=result.eligibility["role_category"],
                employer_url=result.identity.url if identity_proven else None,
                employer_requisition_id=result.identity.requisition_id if identity_proven else None,
                candidate_url=candidate, expires_at=result.expires_at,
                evidence={
                    "listing_reason": result.listing_reason,
                    "application_reason": match if match in {"identity_changed", "ambiguous_identity"} else result.application_reason,
                    "eligibility": result.eligibility,
                    "match": match,
                    "application_target": result.application_target if identity_proven else None,
                    "destination_hosts": list(result.destination_hosts),
                    "source_attribution": posting.raw_metadata.get("source_attribution"),
                    "apply_policy": posting.raw_metadata.get("apply_policy"),
                    "source_url": posting.source_url,
                    "supplied_apply_url": posting.apply_url,
                },
            ))
            return ticket.id


def review_candidates(db, check_id: UUID) -> list[UUID]:
    """Same company and title suggest review only, never an automatic merge."""
    check = db.get(RemoteFeedVerificationCheck, check_id)
    if check is None:
        return []
    observation = db.get(RemoteFeedObservation, check.observation_id)
    checks = RemoteFeedVerificationCheck
    latest = _latest_subquery()
    rows = db.execute(select(checks, RemoteFeedObservation).join(
        latest, latest.c.revision == checks.revision,
    ).join(
        RemoteFeedObservation, RemoteFeedObservation.id == checks.observation_id,
    ).where(
        checks.employer_key == check.employer_key, checks.title_key == check.title_key,
        RemoteFeedObservation.source_id != observation.source_id,
        checks.source_run_id == RemoteFeedObservation.last_run_id,
    ))
    return sorted({
        row.id for candidate, row in rows
        if check.opening_id is None or candidate.opening_id != check.opening_id
    }, key=str)


def offline_eligible_rows(now: datetime):
    """Shared fresh-fixture predicate for selections and the operator catalog."""
    checks = RemoteFeedVerificationCheck
    latest = _latest_subquery()
    return select(checks, RemoteFeedObservation, RemoteFeedSource).join(
        latest, latest.c.revision == checks.revision,
    ).join(
        RemoteFeedObservation, RemoteFeedObservation.id == checks.observation_id,
    ).join(
        RemoteFeedSource, RemoteFeedSource.source_id == RemoteFeedObservation.source_id,
    ).where(
        checks.opening_id.is_not(None),
        checks.listing_status == "verified", checks.application_status == "verified",
        checks.india_eligibility == "eligible", checks.role_category.in_(("technical", "adjacent")),
        checks.candidate_url.is_not(None),
        checks.configuration_version == RemoteFeedSource.configuration_version,
        checks.source_run_id == RemoteFeedObservation.last_run_id,
        RemoteFeedSource.offline_enabled.is_(True),
        RemoteFeedSource.permission_metadata["approved_use"].as_string() == "offline_fixture_only",
        checks.checked_at > now - FRESHNESS,
        checks.checked_at <= now,
        or_(checks.expires_at.is_(None), checks.expires_at > now),
    )


def offline_selection(db, opening_id: UUID, *, now: datetime) -> OfflineSelection | None:
    """Fresh staging-only projection. No candidate endpoint invokes it."""
    checks = RemoteFeedVerificationCheck
    rows = db.execute(offline_eligible_rows(now).where(checks.opening_id == opening_id)
                      .order_by(checks.checked_at.desc(), checks.revision.desc()))
    for check, row, source in rows:
        if _aware(check.checked_at) > now:
            continue
        posting = RawJobPosting.model_validate(row.payload)
        expiry = expiry_at(posting.raw_metadata.get("expires_at"))
        if expiry is not None and expiry <= now:
            continue
        return OfflineSelection(opening_id, row.id, source.source_id, check.id, check.candidate_url,
                                check.evidence["source_attribution"])
    return None

