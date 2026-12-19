"""Operator-only projection of fresh remote-feed fixture verification evidence."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from hiristai_database.remote_feed_models import (
    RemoteFeedCheckpoint,
    RemoteFeedObservation,
    RemoteFeedRun,
    RemoteFeedSource,
    RemoteFeedVerificationCheck,
)
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from ..discovery.remote_execution import LIVE_USE
from ..discovery.remote_release import (
    RemotePilotFlags,
    RemoteReleaseDecision,
    RemoteSourceId,
    assess_remote_release,
    pilot_flags,
)
from ..providers.contracts import RawJobPosting
from ..providers.registry import REMOTE_FEED_TYPES
from ..verification.remote_verification import offline_eligible_rows


def candidate_publication_enabled():
    flags = pilot_flags()
    return flags.live_publication_requested and not flags.offline_pilot_requested


def candidate_rows(now):
    """Only actual live observations, current source admission and explicit India evidence."""
    observation = RemoteFeedObservation
    metadata = observation.payload["raw_metadata"]
    expiry = metadata["expires_at"].as_string()
    return select(observation).join(RemoteFeedSource, RemoteFeedSource.source_id == observation.source_id).join(
        RemoteFeedRun, RemoteFeedRun.id == observation.last_run_id,
    ).where(
        RemoteFeedSource.permission_metadata["approved_use"].as_string() == LIVE_USE,
        RemoteFeedRun.configuration_version == RemoteFeedSource.configuration_version,
        RemoteFeedRun.status == "committed",
        RemoteFeedRun.evidence["live_collection"].as_boolean().is_(True),
        metadata["live_collection"].as_boolean().is_(True),
        metadata["india_eligibility"].as_string() == "eligible",
        observation.last_seen_at >= now - timedelta(days=7),
        or_(expiry.is_(None), expiry > now.isoformat()),
    )


def search_candidates(db, now, *, q, roles, region, remote_type, employment_type, seniority,
                      skill, status, sort, page, page_size):
    if (region not in (None, "", "india") or remote_type not in (None, "", "remote")
            or status != "active" or seniority not in (None, "", "unknown") or skill):
        return [], 0
    stmt = candidate_rows(now)
    observation = RemoteFeedObservation
    posting = observation.payload
    if q and q.strip():
        stmt = stmt.where(or_(*(posting[field].as_string().icontains(q.strip(), autoescape=True)
                                for field in ("title", "company_name", "description_html_or_text"))))
    if roles:
        stmt = stmt.where(or_(*(posting["title"].as_string().icontains(role, autoescape=True) for role in roles)))
    if employment_type:
        stmt = stmt.where(posting["employment_type_hint"].as_string() == employment_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if sort == "posted_at":
        stmt = stmt.order_by(posting["posted_at"].as_string().desc().nullslast())
    rows = db.scalars(stmt.order_by(observation.last_seen_at.desc(), observation.id)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total


class RemotePilotJob(BaseModel):
    fixture_only: Literal[True] = True
    verification_status: Literal["fixture_verified"] = "fixture_verified"
    id: UUID
    title: str
    company_name: str
    source_id: RemoteSourceId
    attribution: str
    source_url: str
    apply_url: str
    location_raw: str | None
    remote_type: str | None
    employment_type: str | None
    excerpt: str
    role_category: Literal["technical", "adjacent"]
    india_eligibility: Literal["eligible"] = "eligible"
    checked_at: datetime
    expires_at: datetime | None


class RemotePilotSearch(BaseModel):
    fixture_only: Literal[True] = True
    items: list[RemotePilotJob]
    total: int
    page: int
    page_size: int


class RemotePilotStatus(BaseModel):
    source_id: RemoteSourceId
    flags: RemotePilotFlags
    offline_enabled: bool | None = None
    live_collection_admitted: bool = False
    candidate_publication_admitted: bool = False
    configuration_version: int | None = None
    traversal_id: UUID | None = None
    has_cursor: bool | None = None
    pages_committed: int | None = None
    traversal_completed: bool | None = None
    lease_expires_at: datetime | None = None
    next_attempt_at: datetime | None = None
    observations: int | None = None
    eligible: int | None = None
    unknown: int | None = None
    ineligible: int | None = None
    unassessed: int | None = None
    fixture_verified_paths: int | None = None
    distinct_fixture_openings: int | None = None
    candidate_openings: int | None = None
    not_preview_ready: int | None = None
    last_outcome: str | None = None
    release: RemoteReleaseDecision


def _ranked(now, *, source_id=None, q=None, opening_id=None):
    checks = RemoteFeedVerificationCheck
    stmt = offline_eligible_rows(now)
    if source_id:
        stmt = stmt.where(RemoteFeedSource.source_id == source_id)
    if opening_id:
        stmt = stmt.where(checks.opening_id == opening_id)
    if q and q.strip():
        posting = RemoteFeedObservation.payload
        stmt = stmt.where(or_(
            posting["title"].as_string().icontains(q.strip(), autoescape=True),
            posting["company_name"].as_string().icontains(q.strip(), autoescape=True),
        ))
    return stmt.with_only_columns(
        checks.id.label("check_id"),
        func.row_number().over(
            partition_by=checks.opening_id, order_by=(checks.checked_at.desc(), checks.revision.desc()),
        ).label("rank"),
        maintain_column_froms=True,
    ).subquery()


def _item(check, observation, source):
    posting = RawJobPosting.model_validate(observation.payload)
    return RemotePilotJob(
        id=check.opening_id, title=posting.title, company_name=posting.company_name,
        source_id=source.source_id, attribution=check.evidence["source_attribution"],
        source_url=posting.source_url, apply_url=check.candidate_url,
        location_raw=posting.location_raw, remote_type=posting.remote_hint,
        employment_type=posting.employment_type_hint,
        excerpt=" ".join(posting.description_html_or_text.split())[:240],
        role_category=check.role_category, checked_at=check.checked_at, expires_at=check.expires_at,
    )


def search_fixture_catalog(db, now, *, source_id=None, q=None, page=1, page_size=20, opening_id=None):
    if not 1 <= page or not 1 <= page_size <= 50:
        raise ValueError("Invalid fixture catalog pagination.")
    if source_id is not None and source_id not in REMOTE_FEED_TYPES:
        raise ValueError("Unknown remote feed source.")
    ranked = _ranked(now, source_id=source_id, q=q, opening_id=opening_id)
    checks = RemoteFeedVerificationCheck
    total = db.scalar(select(func.count()).select_from(ranked).where(ranked.c.rank == 1)) or 0
    rows = db.execute(select(checks, RemoteFeedObservation, RemoteFeedSource).select_from(ranked).join(
        checks, checks.id == ranked.c.check_id,
    ).join(
        RemoteFeedObservation, RemoteFeedObservation.id == checks.observation_id,
    ).join(
        RemoteFeedSource, RemoteFeedSource.source_id == RemoteFeedObservation.source_id,
    ).where(ranked.c.rank == 1).order_by(
        checks.checked_at.desc(), checks.revision.desc(),
    ).offset((page - 1) * page_size).limit(page_size))
    return RemotePilotSearch(items=[_item(*row) for row in rows], total=total, page=page, page_size=page_size)


def disabled_status(flags: RemotePilotFlags, now):
    """Do not touch a possibly unmigrated database when the pilot is disabled."""
    return [
        RemotePilotStatus(
            source_id=source_id, flags=flags,
            release=assess_remote_release(
                source_id, configuration_version=None, min_poll_minutes=None, permission_metadata=None, now=now,
            ),
        )
        for source_id in sorted(REMOTE_FEED_TYPES)
    ]


def source_status(db, flags: RemotePilotFlags, now):
    checks = RemoteFeedVerificationCheck
    latest = select(checks.observation_id, func.max(checks.revision).label("revision")).group_by(
        checks.observation_id,
    ).subquery()
    result = []
    for source in db.scalars(select(RemoteFeedSource).order_by(RemoteFeedSource.source_id)):
        checkpoint = db.get(RemoteFeedCheckpoint, source.source_id)
        observations = db.scalar(select(func.count(RemoteFeedObservation.id)).where(
            RemoteFeedObservation.source_id == source.source_id,
        )) or 0
        eligibility = dict(db.execute(select(checks.india_eligibility, func.count()).join(
            latest, latest.c.revision == checks.revision,
        ).join(
            RemoteFeedObservation, RemoteFeedObservation.id == checks.observation_id,
        ).where(
            RemoteFeedObservation.source_id == source.source_id,
            checks.source_run_id == RemoteFeedObservation.last_run_id,
            checks.configuration_version == source.configuration_version,
        ).group_by(checks.india_eligibility)).all())
        eligible_rows = offline_eligible_rows(now).where(
            RemoteFeedSource.source_id == source.source_id,
        ).with_only_columns(checks.id, checks.opening_id, maintain_column_froms=True).subquery()
        verified_paths, distinct_openings = db.execute(select(
            func.count(eligible_rows.c.id), func.count(func.distinct(eligible_rows.c.opening_id)),
        )).one()
        live_candidates = 0
        if flags.live_publication_requested and not flags.offline_pilot_requested:
            live_candidates = db.scalar(select(func.count()).select_from(candidate_rows(now).where(
                RemoteFeedObservation.source_id == source.source_id,
            ).subquery())) or 0
        result.append(RemotePilotStatus(
            source_id=source.source_id, flags=flags, offline_enabled=source.offline_enabled,
            live_collection_admitted=flags.live_collection_requested and not flags.offline_pilot_requested
            and source.permission_metadata.get("approved_use") == LIVE_USE,
            candidate_publication_admitted=flags.live_publication_requested and not flags.offline_pilot_requested
            and source.permission_metadata.get("approved_use") == LIVE_USE,
            configuration_version=source.configuration_version,
            traversal_id=checkpoint.traversal_id if checkpoint else None,
            has_cursor=bool(checkpoint and checkpoint.cursor),
            pages_committed=checkpoint.pages_committed if checkpoint else 0,
            traversal_completed=bool(checkpoint and checkpoint.completed_at),
            lease_expires_at=source.lease_expires_at, next_attempt_at=source.next_attempt_at,
            observations=observations, eligible=eligibility.get("eligible", 0),
            unknown=eligibility.get("unknown", 0), ineligible=eligibility.get("ineligible", 0),
            unassessed=observations - sum(eligibility.values()),
            fixture_verified_paths=verified_paths, distinct_fixture_openings=distinct_openings,
            candidate_openings=live_candidates,
            not_preview_ready=observations - verified_paths, last_outcome=source.last_outcome,
            release=assess_remote_release(
                source.source_id, configuration_version=source.configuration_version,
                min_poll_minutes=source.min_poll_minutes, permission_metadata=source.permission_metadata, now=now,
            ),
        ))
    return result

