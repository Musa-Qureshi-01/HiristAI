"""Candidate projection of JobSpy listings and verified Apply paths."""

import os
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from hiristai_database.jobspy_models import (
    JobSpyApplyPath,
    JobSpyBoardState,
    JobSpyObservation,
    JobSpyOpening,
    JobSpyPilotRun,
    JobSpyVerificationCheck,
)
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import aliased

from ..verification.jobspy_evidence import BOARD_HOSTS, _board_listing, fixture_url
from ..verification.jobspy_live import DISPLAY_BOARDS
from ..verification.jobspy_pilot import FRESHNESS


def publication_enabled() -> bool:
    return os.getenv("JOBSPY_PUBLICATION_ENABLED", "").strip().lower() == "true"


def _publication_boards() -> set[str]:
    return set(os.getenv("JOBSPY_PUBLISH_BOARDS", "naukri,indeed").replace(" ", "").split(","))


def original_listing_url(board: str, url: str) -> str:
    """Return a board-owned listing URL suitable for an external link."""
    try:
        url = fixture_url(url)
    except ValueError:
        return ""
    return url if urlsplit(url).hostname in BOARD_HOSTS[board] and _board_listing(board, url) else ""


def published_listings(now: datetime):
    opening, path, obs, check = (
        JobSpyOpening, JobSpyApplyPath, JobSpyObservation, JobSpyVerificationCheck,
    )
    newer = aliased(check)
    cutoff = now - FRESHNESS
    eligible = (
        select(
            opening.id.label("opening_id"), path.id.label("path_id"), obs.id.label("observation_id"),
            check.id.label("check_id"),
            func.row_number().over(
                partition_by=opening.id,
                order_by=((opening.selected_path_id == path.id).desc().nullslast(),
                          path.verified_at.desc(), path.id),
            ).label("rank"),
        )
        .join(path, opening.id == path.opening_id)
        .join(obs, obs.id == path.observation_id)
        .join(JobSpyBoardState, JobSpyBoardState.board == obs.board)
        .join(check, (check.observation_id == obs.id) & (check.opening_id == opening.id))
        .join(JobSpyPilotRun, JobSpyPilotRun.id == check.source_run_id)
        .where(
            obs.board.in_(sorted(_publication_boards().intersection(DISPLAY_BOARDS))),
            JobSpyBoardState.offline_enabled.is_(True),
            JobSpyPilotRun.configuration_version == JobSpyBoardState.configuration_version,
            opening.published_at.is_not(None),
            path.status == "verified", path.verified_at > cutoff,
            check.listing_status == "verified", check.checked_at > cutoff,
            check.path_id == path.id,
            ~select(newer.id).where(
                newer.observation_id == obs.id, newer.revision > check.revision,
            ).exists(),
        )
    ).subquery()
    return (
        select(opening, path, obs, check).select_from(eligible)
        .join(opening, opening.id == eligible.c.opening_id)
        .join(path, path.id == eligible.c.path_id)
        .join(obs, obs.id == eligible.c.observation_id)
        .join(check, check.id == eligible.c.check_id)
        .where(eligible.c.rank == 1)
    )


def candidate_listings(now: datetime):
    """Read saved observations for approved boards when temporary display is enabled."""
    verified = published_listings(now)
    posting = JobSpyVerificationCheck.evidence["verified_posting"]
    if os.getenv("JOBSPY_SHOW_UNVERIFIED", "").strip().lower() != "true":
        return verified, JobSpyOpening.id, posting

    opening, path, obs, check, run, state = (
        JobSpyOpening, JobSpyApplyPath, JobSpyObservation, JobSpyVerificationCheck,
        JobSpyPilotRun, JobSpyBoardState,
    )
    verified = verified.with_only_columns(
        opening.id.label("opening_id"), path.id.label("path_id"),
        obs.id.label("observation_id"), check.id.label("check_id"),
    ).subquery()
    latest = aliased(check)
    latest_check_id = (
        select(latest.id).where(latest.observation_id == obs.id)
        .order_by(latest.revision.desc()).limit(1).correlate(obs).scalar_subquery()
    )
    closed = select(latest.id).where(
        latest.id == latest_check_id,
        or_(latest.listing_status == "expired", latest.evidence["path_reason"].as_string() == "closed"),
    ).exists()
    saved = (
        select(opening, path, obs, check).select_from(obs)
        .join(state, state.board == obs.board)
        .join(run, run.id == obs.last_run_id)
        .outerjoin(verified, verified.c.observation_id == obs.id)
        .outerjoin(opening, opening.id == verified.c.opening_id)
        .outerjoin(path, path.id == verified.c.path_id)
        .outerjoin(check, check.id == verified.c.check_id)
        .where(or_(
            opening.id.is_not(None),
            (obs.board.in_(sorted(_publication_boards() & {"naukri", "indeed", "linkedin"}))
             & state.offline_enabled.is_(True)
             & (run.configuration_version == state.configuration_version)
             & (obs.last_seen_at >= now - timedelta(days=7))
             & ~closed),
        ))
    )
    candidate_posting = case((check.id.is_not(None), posting), else_=obs.payload)
    return saved, func.coalesce(opening.id, obs.id), candidate_posting


def search(db, now, *, q, roles, region, remote_type, employment_type, seniority, skill,
           status, sort, page, page_size):
    if (region not in (None, "", "india") or status != "active"
            or seniority not in (None, "", "unknown") or (skill and skill.strip())):
        return [], 0
    stmt, listing_id, posting = candidate_listings(now)
    title = posting["title"].as_string()
    if q and q.strip():
        stmt = stmt.where(or_(*(
            posting[field].as_string().icontains(q.strip(), autoescape=True)
            for field in ("title", "company_name", "description_html_or_text")
        )))
    if roles:
        stmt = stmt.where(or_(*(title.icontains(role, autoescape=True) for role in roles)))
    if remote_type:
        stmt = stmt.where(func.coalesce(posting["remote_hint"].as_string(), "unknown") == remote_type)
    if employment_type:
        stmt = stmt.where(
            func.coalesce(posting["employment_type_hint"].as_string(), "unknown") == employment_type,
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if sort == "posted_at":
        stmt = stmt.order_by(posting["posted_at"].as_string().desc().nullslast())
    stmt = stmt.order_by(JobSpyObservation.last_seen_at.desc(), listing_id)
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total
