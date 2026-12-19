"""Verify saved board listings using the restricted Job Search HTTP transport."""

from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from hiristai_database.jobspy_models import JobSpyObservation, JobSpyVerificationCheck
from sqlalchemy import func, or_, select

from ..security import UnsafeUrlError, safe_http_get
from .jobspy_evidence import (
    BOARD_HOSTS,
    PageFixture,
    Verification,
    _board_listing,
    _posting,
    fixture_url,
    verify_fixture,
)
from .jobspy_pilot import JobSpyPilotVerification

DISPLAY_BOARDS = ("naukri", "indeed", "glassdoor", "bayt")
RECHECK_INTERVAL = timedelta(hours=6)
ACCESS_DENIED = {401, 403, 429}
DENIED_LISTINGS = {f"listing_http_{code}" for code in ACCESS_DENIED}
DENIED_PATHS = {f"apply_http_{code}" for code in ACCESS_DENIED}


def _get_page(url: str, hosts: frozenset[str]) -> PageFixture | None:
    try:
        response = safe_http_get(url, allowed_hosts=hosts, timeout=8, max_bytes=512_000)
    except (httpx.HTTPError, UnsafeUrlError, TimeoutError, ValueError):
        return None
    final = str(response.url)
    return PageFixture(
        final, response.text, response.status_code,
        response.headers.get("content-type", ""), (final,) if final != url else (),
    )


def verify_live_posting(board, posting, *, fetch=_get_page, employer_hosts=frozenset()) -> Verification:
    hosts = BOARD_HOSTS[board]
    try:
        start = fixture_url(posting.source_url)
        if urlsplit(start).hostname not in hosts or not _board_listing(board, start):
            return Verification("unverified", "unproven_board_opening")
    except ValueError:
        return Verification("expired", "invalid_destination")
    listing = fetch(start, hosts)
    if listing and listing.status in ACCESS_DENIED:
        return Verification("temporarily_failed", f"listing_http_{listing.status}")

    employer_host = employer_url = employer_page = None

    def inspect(apply_page=None):
        return verify_fixture(
            board, posting, listing=listing, employer_host=employer_host, employer_url=employer_url,
            employer_page=employer_page, apply_page=apply_page,
        )

    evidence = inspect()
    if evidence.listing_status == "verified" and listing and employer_hosts:
        same_as = _posting(BeautifulSoup(listing.body, "html.parser")).get("sameAs")
        if isinstance(same_as, str):
            try:
                candidate_url = fixture_url(same_as)
                candidate_host = urlsplit(candidate_url).hostname
            except ValueError:
                candidate_host = None
            if candidate_host in employer_hosts and not any(
                candidate_host in board_hosts for board_hosts in BOARD_HOSTS.values()
            ):
                employer_host, employer_url = candidate_host, candidate_url
                employer_page = fetch(employer_url, frozenset({employer_host}))
                evidence = inspect()
    if evidence.listing_status != "verified" or not evidence.apply_url:
        return evidence
    if evidence.apply_url == start:
        return Verification("verified", evidence.listing_reason, evidence.identity, "failed", "apply_self_link")
    apply_hosts = hosts | ({employer_host} if employer_host else set())
    if urlsplit(evidence.apply_url).hostname not in apply_hosts:
        return evidence
    apply_page = (
        employer_page if evidence.apply_url == employer_url
        else fetch(evidence.apply_url, frozenset(apply_hosts))
    )
    if apply_page and apply_page.status in ACCESS_DENIED:
        return Verification(
            "verified", evidence.listing_reason, evidence.identity,
            "temporarily_failed", f"apply_http_{apply_page.status}",
            evidence.apply_url, evidence.label, evidence.destination_hosts,
        )
    return inspect(apply_page)


def verify_saved_board(sessions, board: str, *, employer_hosts=frozenset()) -> dict:
    now = datetime.now(UTC)
    due_before = now - RECHECK_INTERVAL
    checks = JobSpyVerificationCheck
    obs = JobSpyObservation
    latest = (
        select(checks.observation_id, func.max(checks.checked_at).label("checked_at"))
        .group_by(checks.observation_id).subquery()
    )
    with sessions() as db:
        recently_denied = db.scalar(
            select(checks.id).join(obs, obs.id == checks.observation_id)
            .where(obs.board == board, checks.checked_at > due_before, or_(
                checks.evidence["listing_reason"].as_string().in_(sorted(DENIED_LISTINGS)),
                checks.evidence["path_reason"].as_string().in_(sorted(DENIED_PATHS)),
            )).limit(1)
        )
        if recently_denied:
            return {"board": board, "status": "cooldown", "checked": 0, "eligible": 0}
        ids = list(db.scalars(
            select(obs.id).outerjoin(latest, latest.c.observation_id == obs.id)
            .where(
                obs.board == board,
                obs.last_seen_at >= now - timedelta(days=7),
                or_(latest.c.checked_at.is_(None), latest.c.checked_at <= due_before),
            )
            .order_by(latest.c.checked_at.asc().nullsfirst(), obs.last_seen_at.desc(), obs.id)
            .limit(5)
        ))
    service = JobSpyPilotVerification(sessions)
    results = {"board": board, "status": "ok", "checked": 0, "eligible": 0}
    for observation_id in ids[:3] if employer_hosts else ids:
        ticket = service.begin(observation_id)
        if ticket is None:
            continue
        evidence = verify_live_posting(board, ticket.posting, employer_hosts=employer_hosts)
        opening_id = service.finish(ticket, evidence)
        results["checked"] += 1
        if opening_id and evidence.path_status == "verified":
            results["eligible"] += 1
        if evidence.listing_reason in DENIED_LISTINGS:
            results["status"] = evidence.listing_reason
            break
        if evidence.path_reason in DENIED_PATHS:
            results["status"] = evidence.path_reason
            break
    return results
