"""Comprehensive security, integration, reliability, and API tests for TASK-05."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hiristai_database.base import Base
from hiristai_database.job_models import (
    Company,
    Job,
    JobSource,
    JobSourceMapping,
    OutboxEvent,
)
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.modules.job_search import run_source_discovery, verify_job_availability
from src.modules.job_search.api import router as jobs_router
from src.modules.job_search.discovery.enrichment import enrich_job_record
from src.modules.job_search.discovery.normalization import canonicalize_url
from src.modules.job_search.providers.contracts import (
    ProviderFetchResult,
    RawJobPosting,
)
from src.modules.job_search.providers.greenhouse import GreenhouseProvider
from src.modules.job_search.security import (
    UnsafeUrlError,
    safe_http_get,
    sanitize_external_html,
    validate_outbound_url,
)
from src.modules.job_search.verification.ghost_signals import compute_ghost_risk_signals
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


def test_discovery_logs_sanitized_rejection_counts(db_sessions, fixture_dns, caplog) -> None:
    valid = RawJobPosting(
        external_id="valid", title="Backend Engineer", company_name="Acme",
        source_url="https://example.com/jobs/valid",
        description_html_or_text="Python backend services",
    )
    postings = [
        valid,
        valid.model_copy(update={"external_id": "missing-title", "title": ""}),
        valid.model_copy(update={"external_id": "missing-url", "source_url": ""}),
        valid.model_copy(update={
            "external_id": "unsafe", "source_url": "https://user:secret-token@127.0.0.1/private",
            "description_html_or_text": "private-payload-marker",
        }),
        valid.model_copy(update={
            "external_id": "metadata-policy", "company_name": "Restricted Company",
            "source_url": "https://example.com/jobs/private-url-marker",
        }),
    ]

    class StaticProvider:
        provider_type = "greenhouse"

        def fetch_jobs(self, board_token_or_url, *, config=None):
            return ProviderFetchResult(provider_type=self.provider_type, jobs=postings)

    with db_sessions.begin() as db:
        source = JobSource(name="Fixture", provider_type="greenhouse", board_token_or_url="private-board-token")
        db.add_all([source, Company(
            name="Restricted Company", normalized_name="restricted company",
            career_validation={"metadata_only": True},
        )])
        db.flush()
        run = run_source_discovery(db, source, provider=StaticProvider())
        assert run.status == "completed"
        assert (run.jobs_fetched, run.jobs_created, run.jobs_updated, run.jobs_deduped) == (5, 1, 0, 0)
        jobs = db.scalars(select(Job)).all()
        assert len(jobs) == 1
        assert jobs[0].verification_status == "unverified"
        assert len(db.scalars(select(JobSourceMapping)).all()) == 1
        assert len(db.scalars(select(OutboxEvent)).all()) == 1
        records = [r for r in caplog.records if r.message.startswith("Job postings rejected")]
        assert len(records) == 1
        assert records[0].args == (
            run.id, source.id, 4,
            {"invalid_value": 1, "missing_title_or_source_url": 2, "unsafe_url": 1},
        )
        for secret in ("secret-token", "private-payload-marker", "private-url-marker", "private-board-token", "https://"):
            assert secret not in records[0].message


def test_new_ingested_job_is_unverified_and_rediscovery_preserves_probe(db_sessions, monkeypatch) -> None:
    from src.modules.job_search.discovery import ingestion
    from src.modules.job_search.verification import availability

    class StaticProvider:
        provider_type = "greenhouse"

        def __init__(self, jobs: list[RawJobPosting]) -> None:
            self._jobs = jobs

        def fetch_jobs(self, board_token_or_url: str, *, config=None) -> ProviderFetchResult:
            return ProviderFetchResult(provider_type="greenhouse", jobs=self._jobs)

    posting = RawJobPosting(
        external_id="gh-verified-later",
        title="Backend Engineer",
        company_name="Acme Corp",
        source_url="https://boards.greenhouse.io/acme/jobs/verified-later",
        location_raw="Bengaluru, India",
        description_html_or_text="Build and operate backend services.",
    )
    monkeypatch.setattr(ingestion, "validate_outbound_url", lambda url: None)
    monkeypatch.setattr(
        availability,
        "safe_http_get",
        lambda url, client=None: httpx.Response(200),
    )

    with db_sessions.begin() as db:
        source = JobSource(
            name="Acme Greenhouse",
            provider_type="greenhouse",
            board_token_or_url="acme",
            region="india",
        )
        db.add(source)
        db.flush()

        first_run = run_source_discovery(db, source, provider=StaticProvider([posting]))
        assert first_run.jobs_created == 1
        job = db.scalar(select(Job).where(Job.canonical_url == posting.source_url))
        assert job is not None
        job_id = job.id
        assert job.status == "active"
        assert job.verification_status == "unverified"
        assert job.last_verified_at is None

        probe = verify_job_availability(db, job)
        assert probe.outcome == "active"
        assert job.verification_status == "verified"
        assert job.last_verified_at is not None
        verified_at = job.last_verified_at

        replay = run_source_discovery(db, source, provider=StaticProvider([posting]))
        assert replay.jobs_created == 0
        assert replay.jobs_updated == 1
        assert job.id == job_id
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
                    verification_status="verified",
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
        "scope": ["admin:jobs"],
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


def test_signed_operator_boundary_for_all_admin_routes(db_sessions, caplog, monkeypatch) -> None:
    from types import SimpleNamespace

    import jwt
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from src.modules.job_search.api import admin_routes

    app = FastAPI()
    app.include_router(jobs_router)
    app.state.sessions = db_sessions
    key = Ed25519PrivateKey.generate()
    app.state.issuer = "test-gateway"
    app.state.audience = "test-core"
    app.state.jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key())
    )

    def headers(subject, scope, **extra):
        now = datetime.now(UTC)
        token = jwt.encode({
            "sub": subject, "scope": scope, "iss": "test-gateway", "aud": "test-core",
            "iat": now, "exp": now.timestamp() + 60, "jti": "fixture-token", **extra,
        }, key, algorithm="EdDSA")
        return {"Authorization": f"Bearer {token}", "x-request-id": "operator-fixture"}

    missing = "00000000-0000-0000-0000-000000000001"
    routes = (
        ("GET", "/sources", None),
        ("POST", "/sources", {"name": "Test", "provider_type": "greenhouse", "board_token_or_url": "test"}),
        ("POST", f"/sources/{missing}/discover", None),
        ("POST", f"/jobs/{missing}/verify", None),
    )
    client = TestClient(app)
    for invalid in (
        headers("user_123", ["user:request"], sid="sess_1", role="admin"),
        headers("service:hiristai-api-gateway", ["admin:jobs"]),
        headers("user_123", "admin:jobs", sid="sess_1"),
        headers("user_123", ["admin:jobs"]),
    ):
        for method, route, body in routes:
            assert client.request(method, route, json=body, headers=invalid).status_code == 403

    caplog.set_level("INFO", logger="uvicorn.error.job_search.audit")
    operator = headers("user_admin", ["admin:jobs"], sid="sess_admin")
    assert client.get("/sources", headers=operator).status_code == 200
    source = client.post("/sources", json=routes[1][2], headers=operator)
    assert source.status_code == 201
    source_id = source.json()["id"]
    monkeypatch.setattr(admin_routes, "run_source_discovery", lambda _db, src: SimpleNamespace(
        id=src.id, source_id=src.id, status="completed", started_at=datetime.now(UTC),
        finished_at=None, jobs_fetched=0, jobs_created=0, jobs_updated=0, jobs_deduped=0,
        duration_ms=0, error_message=None,
    ))
    assert client.post(f"/sources/{source_id}/discover", headers=operator).status_code == 200
    with db_sessions.begin() as db:
        job = Job(
            company_name="Test", title="Engineer", normalized_title="engineer",
            canonical_url="https://example.com/jobs/1", description_text="Software Engineer",
            content_hash="content", fingerprint="fingerprint",
        )
        db.add(job)
        db.flush()
        job_id = job.id
    monkeypatch.setattr(admin_routes, "verify_job_availability", lambda *_: SimpleNamespace(
        outcome="verified", http_status=200,
    ))
    assert client.post(f"/jobs/{job_id}/verify", headers=operator).status_code == 200
    assert '"actor": "user_admin"' in caplog.text
    assert '"request_id": "operator-fixture"' in caplog.text
    assert f'"target": "{source_id}"' in caplog.text
    assert f'"target": "{job_id}"' in caplog.text
    assert '"outcome": "completed"' in caplog.text
    assert '"outcome": "verified"' in caplog.text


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


def test_candidate_catalog_titles_and_ranked_pages(db_sessions):
    from uuid import uuid4

    from hiristai_database.matching_models import Recommendation
    from hiristai_database.models import Profile

    with db_sessions.begin() as db:
        profile = Profile(clerk_id="user_catalog")
        db.add(profile)
        jobs = []
        for index, title in enumerate([
            "Backend Engineer", "Senior Backend Engineer", "Backend Developer",
            "Product Manager", "Closed Backend Engineer",
        ]):
            job = Job(title=title, normalized_title=title.lower(), company_name="Acme",
                      canonical_url=f"https://example.com/jobs/{index}", fingerprint=str(index),
                      content_hash=str(index), description_text="Work alongside backend engineers.",
                      skills=["Python"], status="closed" if index == 4 else "active",
                      verification_status="verified" if index < 3 else "unverified")
            jobs.append(job)
            db.add(job)
        db.flush()
        for job, score in zip(jobs, [0, 0.8, None, 0.99], strict=False):
            if score is not None:
                db.add(Recommendation(profile_id=profile.id, job_id=job.id, evaluation_id=uuid4(), rank_score=score))

    app = FastAPI()
    app.include_router(jobs_router)
    app.state.sessions = db_sessions
    app.dependency_overrides[claims] = lambda: {"sub":"user_catalog", "sid":"session", "scope":["user:request"]}
    client = TestClient(app)
    params = {"role":["Backend", "Engineer"], "sort":"match", "page_size":1, "skill":"python"}
    results = [client.get("/jobs", params=params | {"page":page}).json() for page in (1,2,3)]
    assert all(result["total"] == 3 for result in results)
    assert [result["items"][0]["match_score"] for result in results] == [0.8, 0, None]
    assert results[0]["items"][0]["excerpt"]
    assert client.get("/jobs/titles", params={"q":"back"}).json() == [
        "Backend Developer", "Backend Engineer", "Senior Backend Engineer"]
    assert client.get("/jobs", params={"page":501}).json()["items"] == []


def test_candidate_catalog_excludes_active_unverified_jobs(db_sessions):
    with db_sessions.begin() as db:
        db.add(Job(
            title="Unverified Engineer", normalized_title="unverified engineer", company_name="Acme",
            canonical_url="https://example.com/jobs/unverified", fingerprint="unverified",
            content_hash="unverified", description_text="Pending availability check.",
            skills=["Python"], status="active", verification_status="unverified",
        ))

    app = FastAPI()
    app.include_router(jobs_router)
    app.state.sessions = db_sessions
    app.dependency_overrides[claims] = lambda: {"sub":"user_catalog", "sid":"session", "scope":["user:request"]}
    client = TestClient(app)
    response = client.get("/jobs", params={"q": "Unverified Engineer"})
    assert response.status_code == 200
    assert response.json()["items"] == []
