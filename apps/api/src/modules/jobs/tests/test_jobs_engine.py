"""Comprehensive security, integration, reliability, and API tests for TASK-05."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hiristai_database.base import Base
from hiristai_database.job_models import Job, JobSource, JobSourceMapping
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.modules.jobs import ingestion as legacy_ingestion
from src.modules.jobs.contracts import ProviderFetchResult, RawJobPosting
from src.modules.jobs.enrichment import enrich_job_record
from src.modules.jobs.ghost_signals import compute_ghost_risk_signals
from src.modules.jobs.ingestion import run_source_discovery, verify_job_availability
from src.modules.jobs.normalizer import canonicalize_url
from src.modules.jobs.providers.greenhouse import GreenhouseProvider
from src.modules.jobs.routes import router as jobs_router
from src.modules.jobs.security import (
    UnsafeUrlError,
    safe_http_get,
    sanitize_external_html,
    validate_outbound_url,
)
from src.modules.user.auth import claims


@pytest.fixture()
def db_sessions():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def fixture_dns(monkeypatch):
    from src.modules.job_search import security

    monkeypatch.setattr(security, "_resolve_host_ips", lambda _host, _port: ("93.184.216.34",))

def test_ssrf_url_validation_and_redirect_blocking(fixture_dns) -> None:
    for bad in (
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://localhost:4000/secret",
        "file:///etc/passwd",
        "https://user:pass@boards-api.greenhouse.io/v1/boards/test/jobs",
    ):
        with pytest.raises(UnsafeUrlError):
            validate_outbound_url(bad)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    with (
        httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False) as client,
        pytest.raises(UnsafeUrlError),
    ):
        safe_http_get("https://example.com/jobs", client=client)


def test_html_sanitization_strips_xss_and_scripts() -> None:
    malicious = (
        '<div><p>Build <b>FastAPI</b> services.</p>'
        '<script>alert("xss")</script>'
        '<iframe src="https://evil.test"></iframe>'
        "<p>3+ years of experience with Python &amp; PostgreSQL.</p></div>"
    )
    clean = sanitize_external_html(malicious)
    assert "script" not in clean.lower()
    assert "alert" not in clean.lower()
    assert "iframe" not in clean.lower()
    assert "Build FastAPI services." in clean
    assert "Python & PostgreSQL." in clean


def test_cross_source_deduplication_and_enrichment_cache(db_sessions, fixture_dns) -> None:
    assert (
        canonicalize_url("https://boards.greenhouse.io/acme/jobs/123/?utm_source=x&gh_src=y")
        == "https://boards.greenhouse.io/acme/jobs/123"
    )

    class StaticProvider:
        provider_type = "greenhouse"

        def __init__(self, jobs: list[RawJobPosting]) -> None:
            self._jobs = jobs

        def fetch_jobs(self, board_token_or_url: str, *, config=None) -> ProviderFetchResult:
            return ProviderFetchResult(provider_type="greenhouse", jobs=self._jobs)

    posting_1 = RawJobPosting(
        external_id="gh-101",
        title="Senior Backend Engineer",
        company_name="Acme Corp",
        source_url="https://boards.greenhouse.io/acme/jobs/101?utm_source=feed",
        location_raw="Bengaluru, India",
        description_html_or_text=(
            "<p>We need 5+ years of experience in Python, FastAPI, PostgreSQL, Redis, and Docker.</p>"
            "<p>Bachelor's degree in Computer Science required.</p>"
        ),
    )
    posting_2 = RawJobPosting(
        external_id="lever-999",
        title="Senior Backend Engineer",
        company_name="Acme Corp",
        source_url="https://jobs.lever.co/acme/999",
        location_raw="Bangalore, India",
        description_html_or_text="Same role posted on Lever with Python and FastAPI.",
    )

    with db_sessions.begin() as db:
        s1 = JobSource(name="Acme GH", provider_type="greenhouse", board_token_or_url="acme", region="india")
        s2 = JobSource(name="Acme Lever", provider_type="lever", board_token_or_url="acme", region="india")
        db.add_all([s1, s2])
        db.flush()

        run1 = run_source_discovery(db, s1, provider=StaticProvider([posting_1]))
        assert run1.jobs_created == 1

        run2 = run_source_discovery(db, s2, provider=StaticProvider([posting_2]))
        assert run2.jobs_deduped == 1
        assert run2.jobs_created == 0

        jobs = db.scalars(select(Job)).all()
        assert len(jobs) == 1
        job = jobs[0]
        assert job.country == "IN"
        assert job.region == "india"
        assert job.seniority == "senior"
        assert job.experience_min_years == 5.0
        assert "FastAPI" in job.skills
        assert job.salary_min is None  # Never fabricated
        assert enrich_job_record(job) is False  # Content-hash cache hit

        mappings = db.scalars(select(JobSourceMapping)).all()
        assert len(mappings) == 2


def test_legacy_ingestion_starts_unverified_and_preserves_probe_history(db_sessions, monkeypatch) -> None:
    class StaticProvider:
        provider_type = "greenhouse"

        def fetch_jobs(self, board_token_or_url: str, *, config=None) -> ProviderFetchResult:
            posting = RawJobPosting(
                external_id="legacy-101",
                title="Backend Engineer",
                company_name="Legacy Acme",
                source_url="https://boards.greenhouse.io/legacy-acme/jobs/101",
                location_raw="Bengaluru, India",
                description_html_or_text="Build backend services.",
            )
            return ProviderFetchResult(provider_type="greenhouse", jobs=[posting])

    monkeypatch.setattr(legacy_ingestion, "validate_outbound_url", lambda url: None)
    monkeypatch.setattr(
        legacy_ingestion,
        "safe_http_get",
        lambda url, client=None: httpx.Response(200),
    )

    with db_sessions.begin() as db:
        source = JobSource(
            name="Legacy Acme Greenhouse",
            provider_type="greenhouse",
            board_token_or_url="legacy-acme",
        )
        db.add(source)
        db.flush()

        first_run = run_source_discovery(db, source, provider=StaticProvider())
        assert first_run.jobs_created == 1
        job = db.scalar(
            select(Job).where(
                Job.canonical_url == "https://boards.greenhouse.io/legacy-acme/jobs/101"
            )
        )
        assert job is not None
        original_id = job.id
        assert job.verification_status == "unverified"
        assert job.last_verified_at is None

        log = verify_job_availability(db, job)
        assert log.outcome == "active"
        verified_at = job.last_verified_at
        assert verified_at is not None

        replay = run_source_discovery(db, source, provider=StaticProvider())
        assert replay.jobs_created == 0
        assert job.id == original_id
        assert job.verification_status == "verified"
        assert job.last_verified_at == verified_at


def test_circuit_breaker_and_verification_safety(db_sessions, fixture_dns) -> None:
    class BrokenProvider:
        provider_type = "greenhouse"

        def fetch_jobs(self, board_token_or_url: str, *, config=None) -> ProviderFetchResult:
            raise TimeoutError("Upstream timed out")

    with db_sessions.begin() as db:
        src = JobSource(name="Broken", provider_type="greenhouse", board_token_or_url="broken")
        db.add(src)
        db.flush()

        for _ in range(3):
            run = run_source_discovery(db, src, provider=BrokenProvider())
            assert run.status == "failed"
        assert src.health_status == "open"
        assert src.circuit_open_until is not None

        skipped = run_source_discovery(db, src, provider=BrokenProvider())
        assert "Circuit breaker is open" in (skipped.error_message or "")

        job = Job(
            company_name="Acme",
            title="Engineer",
            normalized_title="engineer",
            canonical_url="https://example.com/jobs/1",
            description_text="A" * 200,
            content_hash="h1",
            fingerprint="f1",
            ghost_risk_signals=[],
            skills=[],
            qualifications=[],
        )
        db.add(job)
        db.flush()

        # Transient 503 must NOT close the job.
        t503 = httpx.MockTransport(lambda req: httpx.Response(503))
        with httpx.Client(transport=t503) as c503:
            log = verify_job_availability(db, job, client=c503)
            assert log.outcome == "unreachable"
            assert job.status == "active"

        # Explicit 404 marks job expired.
        t404 = httpx.MockTransport(lambda req: httpx.Response(404))
        with httpx.Client(transport=t404) as c404:
            log = verify_job_availability(db, job, client=c404)
            assert log.outcome == "expired"
            assert job.status == "expired"


def test_ghost_risk_signals_are_explainable() -> None:
    now = datetime.now(UTC)
    score, signals = compute_ghost_risk_signals(
        posted_at=now - timedelta(days=60),
        first_seen_at=now - timedelta(days=40),
        last_verified_at=None,
        description_text="Short.",
        repost_count=3,
        now=now,
    )
    assert score == 1.0
    codes = {s["code"] for s in signals}
    assert {"stale_posting_age", "unverified_long_open", "sparse_description", "repeated_reposting"} <= codes


def test_search_api_and_authorization_boundaries(db_sessions) -> None:
    app = FastAPI()
    app.include_router(jobs_router)
    app.state.sessions = db_sessions

    with db_sessions.begin() as db:
        db.add(
            Job(
                company_name="Linear",
                title="Staff Platform Engineer",
                normalized_title="staff platform engineer",
                canonical_url="https://linear.app/jobs/staff",
                region="europe",
                remote_type="remote",
                seniority="staff",
                description_text="Build distributed systems with TypeScript and PostgreSQL.",
                content_hash="abc",
                fingerprint="fp1",
                skills=["TypeScript", "PostgreSQL"],
                qualifications=[],
                ghost_risk_signals=[],
            )
        )

    # Unauthenticated request -> 401
    anon_client = TestClient(app)
    assert anon_client.get("/jobs").status_code == 401

    # Candidate token -> can search /jobs, blocked from admin /sources
    app.dependency_overrides[claims] = lambda: {
        "sub": "user_123",
        "sid": "sess_1",
        "scope": ["user:request"],
    }
    candidate_client = TestClient(app)
    res = candidate_client.get("/jobs", params={"q": "Platform", "region": "europe"})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    job_id = body["items"][0]["id"]

    detail = candidate_client.get(f"/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["company_name"] == "Linear"

    assert candidate_client.post(
        "/sources",
        json={"name": "Test", "provider_type": "greenhouse", "board_token_or_url": "test"},
    ).status_code == 403

    # Admin token -> can register source, SSRF URL rejected with 422
    app.dependency_overrides[claims] = lambda: {
        "sub": "user_admin",
        "sid": "sess_admin",
        "scope": ["user:request", "admin:jobs"],
        "role": "admin",
    }
    admin_client = TestClient(app)
    assert (
        admin_client.post(
            "/sources",
            json={
                "name": "Bad",
                "provider_type": "greenhouse",
                "board_token_or_url": "http://127.0.0.1/jobs",
            },
        ).status_code
        == 422
    )
    ok = admin_client.post(
        "/sources",
        json={"name": "Anthropic", "provider_type": "greenhouse", "board_token_or_url": "anthropic"},
    )
    assert ok.status_code == 201


@pytest.mark.usefixtures("live_provider")
def test_live_permitted_greenhouse_source() -> None:
    """Verify real public ATS discovery against Greenhouse's public board API."""
    provider = GreenhouseProvider()
    result = provider.fetch_jobs("anthropic")
    assert result.provider_type == "greenhouse"
    assert len(result.jobs) > 0
    sample = result.jobs[0]
    assert sample.title
    assert sample.source_url.startswith("https://")
