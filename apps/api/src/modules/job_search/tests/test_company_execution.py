from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event, local
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hirest_ai.contracts import RawCompletion, TokenUsage
from hiristai_database.base import Base
from hiristai_database.job_models import (
    Company,
    CompanySourceExecution,
    DiscoveryRun,
    Job,
    JobSource,
    JobSourceMapping,
    OutboxEvent,
)
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from src.modules.job_search.discovery import ai_recovery
from src.modules.job_search.discovery import company_execution as execution
from src.modules.job_search.providers import generic_career
from src.modules.job_search.providers.contracts import (
    ProviderFetchResult,
    RawJobPosting,
)


@pytest.fixture
def harness(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'company.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    time = [datetime(2026, 12, 8, tzinfo=UTC)]
    enabled = [True]
    transaction = local()

    @event.listens_for(engine, "begin")
    def began(_connection):
        transaction.active = True

    @event.listens_for(engine, "commit")
    @event.listens_for(engine, "rollback")
    def ended(_connection):
        transaction.active = False

    def fetch(spec):
        assert not getattr(transaction, "active", False)
        return ProviderFetchResult(provider_type=spec.provider_type, completeness="complete", jobs=[RawJobPosting(
            external_id="entry", company_name=spec.company_name, title="Software Engineer",
            source_url=f"https://{spec.board_token}.example.com/jobs/1",
        )])

    def validate(url, **_):
        assert not getattr(transaction, "active", False)
        return url

    monkeypatch.setattr(execution, "validate_outbound_url", validate)
    service = execution.CompanyExecution(sessions, enabled=lambda: enabled[0], clock=lambda: time[0], collector=fetch)
    with sessions.begin() as db:
        for index in (1, 2):
            name = f"Employer{index}"
            host = f"{name.lower()}.example.com"
            company = Company(
                name=name, normalized_name=name.lower(), registry_domain_key=host, career_source_status="ready",
            )
            db.add(company)
            db.flush()
            db.add(JobSource(
                id=UUID(int=index), name=name, board_token_or_url=name.lower(), provider_type="lever",
                company_id=company.id, enabled=True, source_kind="company_career",
                validation_state="validated", configuration_version=1,
                official_domain_evidence={"domain": host, "domain_reference": "directory", "observed_url": f"https://{host}/careers"},
                permission_metadata={"reference": "fixture", "ats_api_allowed": True},
            ))
    yield service, sessions, time, enabled
    engine.dispose()


def test_staggered_initial_due_times_and_rolling_success(harness):
    service, sessions, time, _ = harness
    start = time[0]
    published = []
    assert service.dispatch(published.append)["published"] == 0
    with sessions() as db:
        rows = db.scalars(select(CompanySourceExecution).order_by(CompanySourceExecution.next_due_at)).all()
    first, second = [execution.initial_due_at(row.source_id, start) for row in rows]
    assert start < first < second < start + execution.DAY
    time[0] = first - timedelta(seconds=1)
    assert service.dispatch(published.append)["published"] == 0
    time[0] = first
    assert service.dispatch(published.append)["published"] == 1
    assert service.execute(published[0]) == "completed"
    assert service.execute(published[0]) == "not_started"
    with sessions() as db:
        due = db.get(CompanySourceExecution, published[0].source_id).next_due_at
    assert due.replace(tzinfo=UTC) == first + execution.DAY
    time[0] = second
    assert service.dispatch(published.append)["published"] == 1
    assert published[0].source_id != published[1].source_id


def test_concurrent_duplicate_and_manual_delivery_share_one_claim(harness):
    service, sessions, _, _ = harness
    source_id = UUID(int=1)
    claim = service.reserve(source_id, manual=True)
    entered, release = Event(), Event()
    collect = service.collector

    def hold(spec):
        entered.set()
        assert release.wait(5)
        return collect(spec)

    service.collector = hold
    with ThreadPoolExecutor() as pool:
        running = pool.submit(service.execute, claim)
        try:
            assert entered.wait(5)
            assert service.execute(claim) == "not_started"
            assert service.manual(source_id).status == "failed"
        finally:
            release.set()
        assert running.result(timeout=5) == "completed"
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 1
        event = db.scalar(select(OutboxEvent))
        job = db.scalar(select(Job))
        assert job.verification_status == "unverified"
        assert event.payload == {"job_id": str(job.id), "source_id": str(source_id)}


def test_india_technical_scope_keeps_only_explicit_work_locations(harness):
    service, sessions, time, _ = harness
    source_id = UUID(int=1)
    with sessions.begin() as db:
        db.get(JobSource, source_id).config = {"india_technical_only": True}

    scope = [
        ("local", "Software Test Engineer I", "Mumbai, IND", ""),
        ("india-remote", "Software Engineer", "Remote", "Applicants based in India are welcome."),
        ("global", "Software Engineer", "Remote", "Applicants worldwide may apply."),
        ("foreign", "Software Engineer", "London", "Applicants based in India are welcome."),
        ("conflicting", "Software Engineer", "Bengaluru", "This position is United States only."),
        ("adjacent", "Technical Program Manager", "Bengaluru", ""),
    ]

    def collect(spec):
        return ProviderFetchResult(provider_type=spec.provider_type, completeness="complete", jobs=[
            RawJobPosting(
                external_id=key, company_name=spec.company_name, title=title,
                source_url=f"https://{spec.board_token}.example.com/jobs/{key}",
                location_raw=location, description_html_or_text=description,
            ) for key, title, location, description in scope
        ])

    service.collector = collect
    run = service.manual(source_id)
    assert run.status == "completed" and run.jobs_fetched == len(scope)
    with sessions() as db:
        mappings = db.scalars(select(JobSourceMapping)).all()
        assert {mapping.external_id for mapping in mappings} == {"local", "india-remote"}
        jobs = db.scalars(select(Job)).all()
        assert all(job.india_eligibility == "eligible" and job.verification_status == "unverified" for job in jobs)

    scope[0] = ("local", "Software Test Engineer I", "London", "")
    time[0] += execution.DAY
    assert service.manual(source_id).status == "completed"
    with sessions() as db:
        mapping = db.scalar(select(JobSourceMapping).where(JobSourceMapping.external_id == "local"))
        assert not mapping.presence_active
        assert db.get(Job, mapping.job_id).status == "closed"


def test_metadata_catalog_requires_verified_opening_apply_path(harness, monkeypatch):
    from types import SimpleNamespace

    from src.modules.job_search.api import candidate_routes
    from src.modules.job_search.verification import availability
    from src.modules.matching.repository import list_active_jobs
    from src.modules.user.auth import current_user

    service, sessions, _, _ = harness
    source_id = UUID(int=1)
    posting_id = "d0c6cf8b-06ea-4a4d-a64e-5434548e3aef"
    apply_url = f"https://jobs.lever.co/employer1/{posting_id}/apply"
    with sessions.begin() as db:
        source = db.get(JobSource, source_id)
        source.config = {"metadata_only": True, "india_technical_only": True}
        db.get(Company, source.company_id).career_validation = {"metadata_only": True}
    posting = RawJobPosting(
        external_id=posting_id, title="Software Engineer", company_name="Employer1",
        source_url=apply_url, apply_url=apply_url, location_raw="Mumbai",
        description_html_or_text="Description that must be discarded", salary_min=10, raw_metadata={"other": "ignored"},
    )
    service.collector = lambda _: ProviderFetchResult(
        provider_type="lever", completeness="complete", jobs=[posting],
    )
    assert service.manual(source_id).status == "completed"
    with sessions() as db:
        job = db.scalar(select(Job))
        job_id = job.id
        assert job.country == "IN" and job.verification_status == "unverified"
        assert job.description_text == "" and not job.skills and job.salary_min is None
        assert db.scalar(select(OutboxEvent)) is None
        assert list_active_jobs(db) == []

    app = FastAPI()
    app.include_router(candidate_routes.router)
    app.state.sessions = sessions
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(user_id="user_fixture")
    detail = f"/jobs/{job_id}"
    reply_state = [apply_url, '<form id="application-form"><input name="name"><input name="email"></form>', 200]

    def probe(url, *, allowed_hosts, **_):
        assert url == apply_url and allowed_hosts == {"jobs.lever.co"}
        return httpx.Response(reply_state[2], text=reply_state[1], request=httpx.Request("GET", reply_state[0]))

    monkeypatch.setattr(availability, "safe_http_get", probe)
    with TestClient(app) as client:
        assert client.get("/jobs").json()["items"] == []
        assert client.get(detail).status_code == 404
        with sessions.begin() as db:
            assert availability.verify_job_availability(db, db.get(Job, job_id)).outcome == "active"
        visible = client.get(detail).json()
        assert client.get("/jobs").json()["items"] == [visible]
        assert visible == {
            "metadata_only": True, "id": str(job_id), "title": "Software Engineer",
            "company_name": "Employer1", "location_raw": "Mumbai", "apply_url": apply_url,
        }

        with sessions.begin() as db:
            source = db.get(JobSource, source_id)
            source.configuration_version += 1
        assert client.get(detail).status_code == 404

        for target, body, code in (
            ("https://jobs.lever.co/employer1", reply_state[1], 200),
            (apply_url, '<form><input name="name"><input name="email"></form>', 200),
            (apply_url, "<p>Applications have closed.</p>", 200),
            (apply_url, "", 404),
        ):
            reply_state[:] = [target, body, code]
            with sessions.begin() as db:
                availability.verify_job_availability(db, db.get(Job, job_id))
            assert client.get(detail).status_code == 404


def test_failed_publish_worker_loss_backoff_and_stale_fence(harness):
    service, sessions, time, _ = harness
    picked = []

    def fail(claim):
        picked.append(claim)
        raise OSError("broker offline")

    service.dispatch(picked.append)
    time[0] = min(execution.initial_due_at(UUID(int=i), time[0]) for i in (1, 2))
    assert service.dispatch(fail)["publish_failures"] == 1
    first = picked.pop()
    assert service.execute(first) == "not_started"
    assert service.reserve(first.source_id, manual=True) is None
    time[0] += timedelta(minutes=1)
    second = service.reserve(first.source_id)
    assert second.fence > first.fence
    assert service._begin(second) is not None
    time[0] += execution.EXECUTION_LEASE
    assert service.reserve(first.source_id) is None
    assert service._finalize(second, error="late completion") is False
    time[0] += timedelta(minutes=2)
    third = service.reserve(first.source_id)
    assert service._begin(third) is not None
    assert service._finalize(third, error="fixture failure") is False
    assert service.reserve(first.source_id, manual=True) is None
    with sessions() as db:
        state = db.get(CompanySourceExecution, first.source_id)
        assert state.next_due_at.replace(tzinfo=UTC) == time[0] + execution.DAY
        assert db.get(DiscoveryRun, second.run_id).error_message == "Worker lease expired."
        assert db.get(DiscoveryRun, first.run_id).error_message == "Task publication failed."
        assert db.scalar(select(func.count()).select_from(Job)) == 0


def test_publish_crash_before_send_is_recovered_by_sweep(harness):
    service, sessions, time, _ = harness
    abandoned = service.reserve(UUID(int=1), manual=True)
    time[0] += execution.PUBLICATION_LEASE
    service.dispatch(lambda _: None)
    with sessions() as db:
        assert db.get(DiscoveryRun, abandoned.run_id).error_message == "Publication lease expired."


def test_source_invalidation_and_rollback_fence_in_flight_work(harness):
    service, sessions, time, enabled = harness
    invalidated = service.reserve(UUID(int=1), manual=True)
    assert service._begin(invalidated) is not None
    with sessions.begin() as db:
        db.get(JobSource, invalidated.source_id).configuration_version += 1
    assert service._finalize(invalidated, error="stale") is False
    affected = service.reserve(UUID(int=2), manual=True)
    assert service._begin(affected) is not None
    enabled[0] = False
    assert service.dispatch(lambda _: pytest.fail("disabled publisher called"))["status"] == "disabled"
    assert service.revoke_claims() == 1
    assert service._finalize(affected, error="late") is False
    assert service.execute(affected) == "not_started"
    with sessions() as db:
        assert db.get(DiscoveryRun, affected.run_id).status == "cancelled"
        assert db.get(CompanySourceExecution, affected.source_id).next_due_at.replace(tzinfo=UTC) >= time[0] + execution.EXECUTION_LEASE
    enabled[0] = True
    assert service.reserve(affected.source_id, manual=True) is None


def test_disabled_queued_source_never_fetches(harness):
    service, sessions, _, _ = harness
    claim = service.reserve(UUID(int=1), manual=True)
    with sessions.begin() as db:
        db.get(JobSource, claim.source_id).enabled = False
    service.collector = lambda _: pytest.fail("disabled source fetched")
    assert service.execute(claim) == "not_started"
    with sessions() as db:
        assert db.get(DiscoveryRun, claim.run_id).status == "cancelled"


def test_mounted_and_legacy_manual_routes_share_the_scheduled_claim(harness, monkeypatch):
    from src.modules.job_search.api import router as canonical_router
    from src.modules.jobs.routes import router as legacy_router
    from src.modules.user.auth import claims

    service, sessions, _, _ = harness
    source = UUID(int=1)
    pending = service.reserve(source, manual=True)
    assert pending
    monkeypatch.setattr(execution, "CompanyExecution", lambda _: service)
    app = FastAPI()
    app.state.sessions = sessions
    app.dependency_overrides[claims] = lambda: {
        "sub": "user_operator", "sid": "sess_operator", "scope": ["admin:jobs"],
    }
    app.include_router(canonical_router)
    app.include_router(legacy_router, prefix="/legacy")
    with TestClient(app) as client:
        for prefix in ("", "/legacy"):
            response = client.post(f"{prefix}/sources/{source}/discover")
            assert response.status_code == 200
            assert response.json()["status"] == "failed"
            assert "already claimed" in response.json()["error_message"]
    assert service.execute(pending) == "completed"


def test_expiry_during_persistence_rolls_back_jobs_and_events(harness, monkeypatch):
    service, sessions, time, _ = harness
    pending = service.reserve(UUID(int=1), manual=True)
    original = execution.persist_company_snapshot

    def persist(*args, **kwargs):
        original(*args, **kwargs)
        time[0] += execution.EXECUTION_LEASE

    monkeypatch.setattr(execution, "persist_company_snapshot", persist)
    assert service.execute(pending) == "stale_or_cancelled"
    assert service.reserve(pending.source_id) is None
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 0
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 0
        assert db.get(DiscoveryRun, pending.run_id).error_message == "Worker lease expired."


def test_generic_incomplete_crawl_and_stale_claim_preserve_listing(harness, monkeypatch):
    service, sessions, time, _ = harness
    source_id = UUID(int=1)
    service.collector = execution.collect_company_postings
    with sessions.begin() as db:
        source = db.get(JobSource, source_id)
        source.provider_type = "generic_career"
        source.board_token_or_url = source.official_domain_evidence["observed_url"]
        source.permission_metadata = {"reference": "test", "generic_extraction_allowed": True}
        source.config = {"company_name": "Employer1", "extraction": {"strategies": [{
            "kind": "xhr", "items": "jobs", "title": "title", "url": "url", "total": "total",
        }]}}

    document = {"jobs": [{"title": "Software Engineer", "url": "/job/1"}], "total": 1}
    stale = False

    def page(url, **_):
        if stale:
            time[0] += execution.EXECUTION_LEASE + timedelta(seconds=1)
        return httpx.Response(200, json=document, request=httpx.Request("GET", url))

    monkeypatch.setattr(generic_career, "safe_http_get", page)
    assert service.execute(service.reserve(source_id, manual=True)) == "completed"
    document.update(jobs=[{"title": "Software Engineer", "url": "/job/2"}], total=2)
    for _ in range(3):
        time[0] += execution.DAY
        assert service.execute(service.reserve(source_id, manual=True)) == "partial"
    stale = True
    document["total"] = 1
    time[0] += execution.DAY
    assert service.execute(service.reserve(source_id, manual=True)) == "stale_or_cancelled"
    with sessions() as db:
        mapping = db.scalar(select(JobSourceMapping).where(JobSourceMapping.source_url.like("%/job/1")))
        assert mapping.presence_active and mapping.consecutive_absences == 0
        assert db.get(Job, mapping.job_id).status == "active"


def test_ai_is_flagged_fenced_and_metered_on_stale_and_duplicate_delivery(harness, monkeypatch):
    service, sessions, time, _ = harness
    source_id = UUID(int=1)
    with sessions.begin() as db:
        source = db.get(JobSource, source_id)
        source.provider_type = "generic_career"
        source.board_token_or_url = source.official_domain_evidence["observed_url"]
        source.permission_metadata = {"reference": "test", "generic_extraction_allowed": True, "ai_recovery_allowed": True}
        source.config = {"company_name": "Employer1", "extraction": {"strategies": [{
            "kind": "html", "rows": ".old", "title": "a", "url": "a", "total": "#total",
        }]}}
    service.collector = execution.collect_company_postings
    html = ['<span id="total">1</span><div class="old"><a href="/job/old">Software Engineer</a></div>']
    hits = []
    stale = [False]

    def page(url, **_):
        return httpx.Response(200, text=html[0], request=httpx.Request("GET", url))

    async def call(_, request):
        hits.append(request.model)
        if stale[0]:
            with sessions.begin() as db:
                db.get(JobSource, source_id).configuration_version += 1
        return RawCompletion(content='{"listings":[0]}', model_used=request.model,
                             usage=TokenUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120))

    monkeypatch.setattr(generic_career, "safe_http_get", page)
    monkeypatch.setattr(ai_recovery, "_complete", call)
    monkeypatch.delenv("JOB_SEARCH_COMPANY_AI_ENABLED", raising=False)
    assert service.execute(service.reserve(source_id, manual=True)) == "completed"
    html[0] = '<span id="total">1</span><div class="new"><a href="/job/new">Data Engineer</a></div>'
    time[0] += execution.DAY
    assert service.execute(service.reserve(source_id, manual=True)) == "partial"
    assert not hits

    monkeypatch.setenv("JOB_SEARCH_COMPANY_AI_ENABLED", "true")
    monkeypatch.setenv("JOB_SEARCH_AI_SOURCE_REQUESTS", "1")
    time[0] += timedelta(minutes=3)
    first = service.reserve(source_id, manual=True)
    assert service.execute(first) == "partial"
    assert service.execute(first) == "not_started"
    time[0] += timedelta(minutes=3)
    assert service.execute(service.reserve(source_id, manual=True)) == "partial"
    assert len(hits) == 1

    time[0] += execution.DAY
    html[0] = '<span id="total">1</span><div class="new"><a href="/job/stale">Platform Engineer</a></div>'
    stale[0] = True
    claim = service.reserve(source_id, manual=True)
    assert service.execute(claim) == "stale_or_cancelled"
    assert len(hits) == 2
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 2
        assert all(m.presence_active and m.consecutive_absences == 0 for m in db.scalars(select(JobSourceMapping)))
        assert db.get(DiscoveryRun, claim.run_id).extraction_evidence["ai_attempts"][0]["total_tokens"] == 120
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 2


def opening(external_id="one", **values):
    return RawJobPosting(**{
        "external_id": external_id, "company_name": "External Name", "title": "Software Engineer",
        "source_url": f"https://example.com/jobs/{external_id}", **values,
    })


def owned_snapshot(service, time, *jobs, source_id=None, state="complete"):
    source_id = source_id or UUID(int=1)
    service.collector = lambda _: ProviderFetchResult(provider_type="lever", jobs=list(jobs), completeness=state)
    claim = service.reserve(source_id, manual=True)
    assert claim is not None
    outcome = service.execute(claim)
    time[0] += execution.DAY
    return claim, outcome


def test_listing_misses_ignore_partial_failures_empty_replay_and_nontech(harness):
    service, sessions, time, _ = harness
    role = opening(location_raw="Bengaluru, India", description_html_or_text="Relocation assistance is provided.", salary_min=100_000)
    unrelated = opening("sales", title="Sales Representative")
    first, outcome = owned_snapshot(service, time, role, unrelated)
    assert outcome == "completed"
    with sessions.begin() as db:
        job = db.scalar(select(Job))
        job_id = job.id
        assert job.india_eligibility == "eligible" and job.career_category == "technical"
        job.last_verified_at = time[0]
        job.verification_status = "verified"
        original_verified_at = time[0]
        mapping = db.scalar(select(JobSourceMapping))
        assert mapping.recruitment_evidence["relocation"]["status"] == "yes"
        assert db.scalar(select(func.count()).select_from(Job)) == 1

    def verify_state(count, present, status):
        with sessions() as db:
            mapping = db.scalar(select(JobSourceMapping))
            assert (mapping.consecutive_absences, mapping.presence_active) == (count, present)
            assert db.get(Job, job_id).status == status

    missed, _ = owned_snapshot(service, time, unrelated)
    assert service.execute(missed) == "not_started" and service.execute(first) == "not_started"
    verify_state(1, True, "active")
    assert owned_snapshot(service, time, unrelated, state="partial")[1] == "partial"
    assert owned_snapshot(service, time, state="failed")[1] == "failed_or_stale"
    assert owned_snapshot(service, time)[1] == "partial"
    verify_state(1, True, "active")

    # A vetted observation for the same posting still resets presence when its role is excluded.
    assert owned_snapshot(service, time, opening(title="Sales Representative"))[1] == "completed"
    verify_state(0, True, "active")
    for count in range(1, 4):
        assert owned_snapshot(service, time, unrelated)[1] == "completed"
        verify_state(count, count < 3, "active" if count < 3 else "closed")
    assert owned_snapshot(service, time, opening())[1] == "completed"
    verify_state(0, True, "active")
    with sessions() as db:
        job = db.get(Job, job_id)
        assert job.salary_min == 100_000 and job.location_raw == "Bengaluru, India"
        assert job.description_text == "Relocation assistance is provided."
        assert job.india_eligibility == "eligible" and job.verification_status == "verified"
        assert job.last_verified_at.replace(tzinfo=UTC) == original_verified_at
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 1


def test_concurrent_two_sources_deduplicate_and_404_does_not_end_presence(harness, monkeypatch):
    from src.modules.job_search.verification import availability

    service, sessions, time, _ = harness
    first_id, second_id = UUID(int=1), UUID(int=2)
    service.collector = lambda _: ProviderFetchResult(provider_type="lever", jobs=[opening()], completeness="complete")
    claims = [service.reserve(source_id, manual=True) for source_id in (first_id, second_id)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(service.execute, claims)) == ["completed", "completed"]
    monkeypatch.setattr(availability, "safe_http_get", lambda *_a, **_kw: type("Probe", (), {"status_code": 404})())
    with sessions.begin() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 1
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 1
        assert db.scalar(select(func.count()).select_from(JobSourceMapping)) == 2
        job = db.scalar(select(Job))
        job_id = job.id
        assert availability.verify_job_availability(db, job).outcome != "expired"
        assert job.status == "active"
        for source_id in (first_id, second_id):
            db.get(JobSource, source_id).absence_threshold = 2
    time[0] += execution.DAY
    other_role = opening("sales", title="Sales Representative")
    for _ in range(2):
        owned_snapshot(service, time, other_role, source_id=first_id)
    with sessions() as db:
        assert db.get(Job, job_id).status == "active"
        assert not db.scalar(select(JobSourceMapping).where(JobSourceMapping.source_id == first_id)).presence_active
    for _ in range(2):
        owned_snapshot(service, time, other_role, source_id=second_id)
    with sessions.begin() as db:
        job = db.get(Job, job_id)
        assert job.status == "closed"
        monkeypatch.setattr(availability, "safe_http_get", lambda *_a, **_kw: type("Probe", (), {"status_code": 200})())
        availability.verify_job_availability(db, job)
        assert job.status == "closed"
    owned_snapshot(service, time, opening(), source_id=first_id)
    with sessions() as db:
        assert db.get(Job, job_id).status == "active"
        assert db.scalar(select(func.count()).select_from(Job)) == 1
