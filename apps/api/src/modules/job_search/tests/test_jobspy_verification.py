"""Offline verification contracts and persistent Apply selection."""

import json
from datetime import UTC, datetime, timedelta
from importlib import import_module
from urllib.parse import urlencode
from uuid import uuid4

import pandas as pd
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hiristai_database.jobspy_models import JobSpyObservation, JobSpyVerificationCheck
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from src.modules.job_search.api.jobspy_offline_routes import router
from src.modules.job_search.discovery.jobspy_execution import JobSpyPilotExecution
from src.modules.job_search.verification.jobspy_evidence import (
    PageFixture,
    verify_fixture,
)
from src.modules.job_search.verification.jobspy_pilot import (
    JobSpyPilotVerification,
    offline_detail,
)

EMPLOYER = "employer.example"
SITES = {
    "naukri": "https://www.naukri.com/job-listings-backend-100",
    "indeed": "https://in.indeed.com/viewjob?jk=abcdef",
    "linkedin": "https://www.linkedin.com/jobs/view/100",
}
TITLE = "Backend Engineer"


def html(*, url=None, req=None, city="Pune", company="Example", link=None):
    posting = {
        "@type": "JobPosting", "title": TITLE, "hiringOrganization": {"name": company},
        "jobLocation": {"address": {"addressCountry": "India", "addressLocality": city}},
    }
    if url:
        posting["sameAs"] = url
    if req:
        posting["identifier"] = {"value": req}
    cta = f'<a data-job-apply href="{link}">Apply</a>' if link else ""
    return f'<script type="application/ld+json">{json.dumps(posting)}</script>{cta}'


def pages(board, *, number="100", req="REQ-100", city="Pune", apply="login", employer=True):
    listing = SITES[board]
    origin = listing.split("/", 3)[2]
    start = f"https://{origin}/apply/{number}"
    company_url = f"https://{EMPLOYER}/jobs/backend-{number}"
    target = f"https://{origin}/login?{urlencode({'next': listing})}"
    if apply == "generic":
        target = f"https://{origin}/login"
    link = company_url if apply == "company" else start
    apply_page = PageFixture(target, redirects=(target,))
    if apply == "timeout":
        apply_page = None
    if apply == "closed":
        apply_page = PageFixture(start, "<main><h1>Job closed</h1></main>")
    if apply == "company":
        apply_page = PageFixture(company_url, html(req=req, city=city))
    return {
        "employer_host": EMPLOYER if employer else None,
        "employer_url": company_url if employer else None,
        "employer_page": PageFixture(company_url, html(req=req, city=city)) if employer else None,
        "listing": PageFixture(listing, html(url=company_url if employer else None, city=city, link=link)),
        "apply_page": apply_page,
    }


@pytest.fixture
def pilot(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'verification.sqlite3'}")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        for migration in ("0016_jobspy_offline_pilot", "0017_jobspy_offline_verify"):
            import_module(f"hiristai_database.migrations.versions.{migration}").upgrade()
    sessions = sessionmaker(engine)
    clock = [datetime.now(UTC)]
    collector = JobSpyPilotExecution(sessions, clock=lambda: clock[0])
    verify = JobSpyPilotVerification(sessions, clock=lambda: clock[0])
    observations = {}
    for board, url in SITES.items():
        assert collector.configure(board, enabled=True, expected_version=0) == 1
        frame = pd.DataFrame([{
            "site": board, "id": "same-board-id", "title": TITLE, "company": "Example", "job_url": url,
        }])
        assert collector.run_fixture(
            board, "backend", uuid4(), expected_version=1, fixture_scrape=lambda frame=frame, **_: frame,
        ) == "success"
        with sessions() as db:
            observations[board] = db.scalar(select(JobSpyObservation.id).where(
                JobSpyObservation.board == board,
            ))
    yield sessions, collector, verify, observations, clock
    engine.dispose()


@pytest.mark.parametrize(
    ("second", "merged"),
    [
        ({"req": None}, True),
        ({"number": "200"}, True),
        ({"number": "200", "req": "REQ-200"}, False),
        ({"req": "REQ-200"}, False),
        ({"city": "Mumbai"}, False),
        ({"employer": False}, False),
    ],
)
def test_cross_board_match_requires_employer_identity_and_geography(pilot, second, merged):
    _, _, verify, ids, _ = pilot
    first = verify.check_fixture(ids["naukri"], **pages("naukri"))
    other = verify.check_fixture(ids["indeed"], **pages("indeed", **second))
    assert first and other
    assert (first == other) is merged


def test_live_verification_probes_same_board_apply_and_stops_on_access_denial(pilot):
    from src.modules.job_search.verification.jobspy_live import verify_live_posting

    _, _, verify, ids, _ = pilot
    ticket = verify.begin(ids["indeed"])
    listing = SITES["indeed"]
    prepared = pages("indeed", employer=False)
    calls = []

    def fetch(url, hosts):
        calls.append((url, hosts))
        return prepared["listing"] if url == listing else prepared["apply_page"]

    result = verify_live_posting("indeed", ticket.posting, fetch=fetch)
    assert result.listing_status == result.path_status == "verified"
    assert len(calls) == 2
    assert all("in.indeed.com" in hosts for _, hosts in calls)
    result = verify_live_posting(
        "indeed", ticket.posting, fetch=lambda *_: PageFixture(listing, status=401),
    )
    assert result.listing_reason == "listing_http_401"
    assert result.apply_url is None


def test_candidate_board_search_and_detail_require_current_verified_apply(pilot, monkeypatch):
    from types import SimpleNamespace

    from src.modules.job_search.api import candidate_routes
    from src.modules.user.auth import current_user

    sessions, _, verify, ids, clock = pilot
    app = FastAPI()
    app.state.sessions = sessions
    app.include_router(candidate_routes.router)
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(user_id="user_fixture")
    monkeypatch.setattr(candidate_routes.queries, "get_job_detail", lambda *_: None)
    monkeypatch.setenv("JOBSPY_PUBLICATION_ENABLED", "true")
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "false")
    monkeypatch.delenv("JOBSPY_SHOW_UNVERIFIED", raising=False)
    with TestClient(app) as client:
        assert client.get("/jobs?source=jobspy").json()["total"] == 0
        opening = verify.check_fixture(ids["indeed"], **pages("indeed", employer=False))
        assert verify.check_fixture(ids["linkedin"], **pages("linkedin", employer=False))
        result = client.get("/jobs?source=jobspy&q=backend").json()
        assert result["total"] == 1
        assert result["items"][0]["source_board"] == "indeed"
        assert result["items"][0]["degree_requirement"] == "unknown"
        detail = client.get(f"/jobs/{opening}").json()
        assert detail["application_path"]["source_board"] == "indeed"
        assert detail["application_path_managed"]
        clock[0] += timedelta(minutes=1)
        verify.check_fixture(ids["indeed"], **pages("indeed", employer=False, apply="closed"))
        assert client.get("/jobs?source=jobspy").json()["total"] == 0
        assert client.get(f"/jobs/{opening}").status_code == 404


def test_candidate_can_browse_saved_listings_without_verified_apply(pilot, monkeypatch):
    from types import SimpleNamespace

    from src.modules.job_search.api import candidate_routes
    from src.modules.user.auth import current_user

    sessions, _, verify, ids, _ = pilot
    app = FastAPI()
    app.state.sessions = sessions
    app.include_router(candidate_routes.router)
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(user_id="user_fixture")
    monkeypatch.setattr(candidate_routes.queries, "get_job_detail", lambda *_: None)
    monkeypatch.setenv("JOBSPY_PUBLICATION_ENABLED", "true")
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "false")
    monkeypatch.setenv("JOBSPY_SHOW_UNVERIFIED", "true")
    monkeypatch.setenv("JOBSPY_PUBLISH_BOARDS", "naukri,indeed")
    with TestClient(app) as client:
        result = client.get("/jobs?source=jobspy&q=backend").json()
        assert result["total"] == 2
        assert {item["source_board"] for item in result["items"]} == {"indeed", "naukri"}
        assert all(item["verification_status"] == "unverified" for item in result["items"])
        detail = client.get(f"/jobs/{ids['indeed']}").json()
        assert detail["canonical_url"].startswith("https://in.indeed.com/viewjob?")
        assert detail["apply_url"] is None and detail["application_path"] is None
        assert detail["application_path_managed"]
        assert client.get(f"/jobs/{ids['linkedin']}").status_code == 404
        monkeypatch.setenv("JOBSPY_PUBLISH_BOARDS", "naukri,indeed,linkedin")
        assert client.get("/jobs?source=jobspy&q=backend").json()["total"] == 3
        linkedin = client.get(f"/jobs/{ids['linkedin']}").json()
        assert linkedin["source_board"] == "linkedin"
        assert linkedin["verification_status"] == "unverified"
        assert linkedin["canonical_url"].startswith("https://www.linkedin.com/jobs/view/")
        assert linkedin["apply_url"] is None
        monkeypatch.setenv("JOBSPY_PUBLISH_BOARDS", "naukri,indeed")

        opening = verify.check_fixture(ids["indeed"], **pages("indeed", employer=False))
        result = client.get("/jobs?source=jobspy").json()
        assert result["total"] == 2
        assert {item["verification_status"] for item in result["items"]} == {"verified", "unverified"}
        assert client.get(f"/jobs/{opening}").json()["application_path"]
        monkeypatch.setenv("JOBSPY_SHOW_UNVERIFIED", "false")
        assert client.get("/jobs?source=jobspy").json()["total"] == 1


@pytest.mark.parametrize(("board", "listing"), [
    ("glassdoor", "https://www.glassdoor.co.in/job-listing/j?jl=123"),
    ("bayt", "https://www.bayt.com/en/india/jobs/backend-engineer-123/"),
])
def test_india_expansion_requires_board_publication_and_verified_apply(pilot, monkeypatch, board, listing):
    from src.modules.job_search.catalog.jobspy import published_listings

    sessions, collector, verify, _, clock = pilot
    with sessions() as db, Operations.context(MigrationContext.configure(db.connection())):
        import_module("hiristai_database.migrations.versions.0018_jobspy_india_boards").upgrade()
        db.commit()
    assert collector.configure(board, enabled=True, expected_version=0) == 1
    frame = pd.DataFrame([{
        "site": board, "id": "opening-123", "title": TITLE, "company": "Example", "job_url": listing,
    }])
    assert collector.run_fixture(
        board, "backend", uuid4(), expected_version=1, fixture_scrape=lambda **_: frame,
    ) == "success"
    with sessions() as db:
        observation_id = db.scalar(select(JobSpyObservation.id).where(JobSpyObservation.board == board))
    origin = listing.split("/", 3)[2]
    apply_url = f"https://{origin}/apply/123"
    login = f"https://{origin}/login?{urlencode({'next': listing})}"
    assert verify.check_fixture(
        observation_id, listing=PageFixture(listing, html(link=apply_url)),
        employer_host=None, employer_url=None, employer_page=None,
        apply_page=PageFixture(login, redirects=(login,)),
    )
    monkeypatch.delenv("JOBSPY_PUBLISH_BOARDS", raising=False)
    with sessions() as db:
        assert not db.execute(published_listings(clock[0])).all()
        monkeypatch.setenv("JOBSPY_PUBLISH_BOARDS", board)
        rows = db.execute(published_listings(clock[0])).all()
        assert len(rows) == 1 and rows[0][2].board == board and rows[0][1].url == apply_url


def test_stale_b_cannot_overwrite_verified_fallback_c(pilot):
    sessions, _, verify, ids, _ = pilot
    opening = verify.check_fixture(ids["naukri"], **pages("naukri"))
    assert verify.check_fixture(ids["linkedin"], **pages("linkedin", apply="company")) == opening
    old_b = verify.begin(ids["indeed"])
    b_result = verify_fixture("indeed", old_b.posting, **pages("indeed"))
    assert verify.check_fixture(ids["naukri"], **pages("naukri", apply="closed")) == opening
    assert verify.finish(old_b, b_result) is None

    app = FastAPI()
    app.state.offline_jobspy_sessions = sessions
    app.include_router(router)
    with TestClient(app) as client:
        response = client.get(f"/jobs/{opening}")
        assert response.status_code == 200
        data = response.json()
        path = data["application_path"]
        assert data["application_path_managed"]
        assert path["job_id"] == str(opening)
        assert path["source_board"] == "linkedin"
        assert path["source_observation_id"] == str(ids["linkedin"])
        assert path["destination_label"] == "the company careers site"
        assert path["url"] == data["apply_url"] == f"https://{EMPLOYER}/jobs/backend-100"
        assert path["verified_at"] and path["path_id"]


def test_temporary_path_keeps_label_until_confirmed_failure_or_expiry(pilot):
    sessions, _, verify, ids, clock = pilot
    opening = verify.check_fixture(ids["naukri"], **pages("naukri", employer=False))
    assert verify.check_fixture(ids["naukri"], **pages("naukri", employer=False, apply="timeout")) == opening
    with sessions() as db:
        _, _, selected = offline_detail(db, opening, now=clock[0])
        assert selected[0].status == "temporarily_failed"
        assert selected[0].destination_label == "Naukri"
    assert verify.check_fixture(ids["naukri"], **pages("naukri", employer=False, apply="closed")) == opening
    app = FastAPI()
    app.state.offline_jobspy_sessions = sessions
    app.include_router(router)
    with TestClient(app) as client:
        data = client.get(f"/jobs/{opening}").json()
        assert data["application_path_managed"]
        assert data["application_path"] is data["apply_url"] is None
    clock[0] += timedelta(hours=23)
    missing = {**pages("naukri", employer=False), "listing": None}
    assert verify.check_fixture(ids["naukri"], **missing) == opening
    with sessions() as db:
        assert offline_detail(db, opening, now=clock[0]) is not None
        assert offline_detail(db, opening, now=clock[0] + timedelta(hours=1)) is None


def test_closed_200_generic_login_invalid_redirect_and_mismatched_employer(pilot):
    _, _, verify, ids, _ = pilot
    ticket = verify.begin(ids["indeed"])
    good = pages("indeed")
    result = verify_fixture("indeed", ticket.posting, **pages("indeed", apply="generic"))
    assert result.path_reason == "generic_login"
    assert result.path_status == "temporarily_failed"
    cases = [
        ("listing", PageFixture(SITES["indeed"], "<main><h1>Job closed</h1></main>"), "closed"),
        ("employer_page", PageFixture(good["employer_url"], html(company="Other")),
         "employer_identity_or_geography_mismatch"),
        ("employer_page", PageFixture(good["employer_url"], html(city="Delhi")),
         "employer_identity_or_geography_mismatch"),
    ]
    for field, page, reason in cases:
        result = verify_fixture("indeed", ticket.posting, **{**good, field: page})
        assert result.listing_status == "expired"
        assert result.listing_reason == reason
    bad = "https://127.0.0.1/apply"
    result = verify_fixture("indeed", ticket.posting, **{
        **good, "apply_page": PageFixture(bad, redirects=(bad,)),
    })
    assert result.path_status == "failed"
    assert result.path_reason == "invalid_destination"


def test_disable_rejects_in_flight_verification(pilot):
    sessions, collector, verify, ids, _ = pilot
    ticket = verify.begin(ids["naukri"])
    result = verify_fixture("naukri", ticket.posting, **pages("naukri"))
    assert collector.configure("naukri", enabled=False, expected_version=1) == 2
    assert verify.finish(ticket, result) is None
    with sessions() as db:
        assert db.scalar(select(JobSpyVerificationCheck.id)) is None


def test_retry_exhaustion_deselects_without_expiring_verified_listing(pilot):
    sessions, _, verify, ids, clock = pilot
    opening = verify.check_fixture(ids["naukri"], **pages("naukri"))
    for attempt in range(3):
        clock[0] += timedelta(minutes=1)
        assert verify.check_fixture(ids["naukri"], **pages("naukri", apply="timeout")) == opening
        with sessions() as db:
            _, _, selected = offline_detail(db, opening, now=clock[0])
            assert (selected is not None) is (attempt < 2)
    with sessions() as db:
        latest = db.scalar(select(JobSpyVerificationCheck).order_by(
            JobSpyVerificationCheck.revision.desc(),
        ).limit(1))
        assert latest.evidence["path_reason"] == "retry_exhausted"


def test_rediscovery_cannot_replace_verified_details(pilot):
    sessions, collector, verify, ids, _ = pilot
    opening = verify.check_fixture(ids["naukri"], **pages("naukri"))
    ticket = verify.begin(ids["naukri"])
    changed = {
        **ticket.posting.model_dump(), "site": "naukri", "id": "same-board-id",
        "title": "Software Engineer", "company": "Unverified replacement",
        "job_url": SITES["naukri"],
    }
    assert collector.run_fixture(
        "naukri", "backend", uuid4(), expected_version=1,
        fixture_scrape=lambda **_: pd.DataFrame([changed]),
    ) == "success"
    result = verify_fixture("naukri", ticket.posting, **pages("naukri", apply="closed"))
    assert verify.finish(ticket, result) is None
    app = FastAPI()
    app.state.offline_jobspy_sessions = sessions
    app.include_router(router)
    with TestClient(app) as client:
        detail = client.get(f"/jobs/{opening}").json()
        assert detail["title"] == TITLE
        assert detail["company_name"] == "Example"
        assert detail["application_path"]["source_board"] == "naukri"
