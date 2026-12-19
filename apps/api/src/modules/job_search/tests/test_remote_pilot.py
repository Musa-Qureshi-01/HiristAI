"""Offline remote worker messages, operator preview and release boundary."""

import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hiristai_database.remote_feed_models import (
    RemoteFeedCheckpoint,
    RemoteFeedObservation,
)
from sqlalchemy import select
from src.modules.job_search import security
from src.modules.job_search.api import router
from src.modules.job_search.catalog.remote_feeds import (
    search_fixture_catalog,
    source_status,
)
from src.modules.job_search.discovery.remote_execution import RemoteFeedExecution
from src.modules.job_search.discovery.remote_pilot import (
    FeedPageBatch,
    FeedPageFixture,
    VerificationFixture,
    next_due_fixture,
    run_fixture_page,
    verify_fixture,
)
from src.modules.job_search.discovery.remote_release import (
    RemotePilotFlags,
    assess_remote_release,
)
from src.modules.job_search.providers.contracts import RawJobPosting
from src.modules.job_search.tests.test_remote_execution import (
    assert_no_catalog_writes,
)
from src.modules.job_search.tests.test_remote_execution import (
    clock as clock,  # noqa: PLC0414
)
from src.modules.job_search.tests.test_remote_execution import (
    storage as storage,  # noqa: PLC0414
)
from src.modules.job_search.tests.test_remote_providers import (
    HIMALAYAS,
    JOBICY,
    REMOTEOK,
    REMOTEOK_NOTICE,
    himalayas_page,
    jobicy_page,
    rss,
    rss_item,
)
from src.modules.job_search.tests.test_remote_verification import (
    fixture_pages,
)
from src.modules.job_search.tests.test_remote_verification import (
    verified_storage as verified_storage,  # noqa: PLC0414
)
from src.modules.user.auth import claims

SOURCES = ("himalayas", "jobicy", "remoteok", "weworkremotely")


def page_for(source, **changes):
    payload = {
        "himalayas": himalayas_page(HIMALAYAS),
        "jobicy": jobicy_page(dict(JOBICY, jobTitle="Software Engineer")),
        "remoteok": [REMOTEOK_NOTICE, REMOTEOK],
        "weworkremotely": rss(rss_item()),
    }[source]
    return FeedPageFixture(
        **dict(source_id=source, run_id=uuid4(), configuration_version=1,
               content_type="application/rss+xml" if isinstance(payload, str) else "application/json",
               body=payload if isinstance(payload, str) else json.dumps(payload), **changes),
    )


def verification_for(sessions, source):
    with sessions() as db:
        row = db.scalar(select(RemoteFeedObservation).where(RemoteFeedObservation.source_id == source))
        raw = RawJobPosting.model_validate(row.payload)
        pages = fixture_pages(source, raw)
        return VerificationFixture(
            source_id=source, observation_id=row.id, source_run_id=row.last_run_id, configuration_version=1,
            **{key: list(value) if key == "employer_hosts" else asdict(value) for key, value in pages.items()},
        )


def test_four_sources_dispatch_verify_and_deduplicate_preview(verified_storage, clock, monkeypatch):
    _, sessions = verified_storage
    monkeypatch.setattr(security, "_resolve_host_ips", lambda *_: pytest.fail("Fixture must never resolve DNS"))
    execution = RemoteFeedExecution(sessions, clock=clock)
    for source in SOURCES:
        execution.configure(source, enabled=True, expected_version=0)
    batch = FeedPageBatch(pages=[page_for(source) for source in SOURCES])
    seen = set()
    for _ in SOURCES:
        selected = next_due_fixture(sessions, batch, now=clock())
        assert selected.source_id not in seen
        seen.add(selected.source_id)
        assert run_fixture_page(sessions, selected, clock=clock) == "committed"
        assert verify_fixture(sessions, verification_for(sessions, selected.source_id), clock=clock)
    assert seen == set(SOURCES)
    assert next_due_fixture(sessions, batch, now=clock()) is None
    with sessions() as db:
        result = search_fixture_catalog(db, clock())
        assert result.total == 1 and len(result.items) == 1
        assert result.items[0].fixture_only
        for source in SOURCES:
            item = search_fixture_catalog(db, clock(), source_id=source).items[0]
            assert item.source_id == source and item.attribution and item.apply_url
        assert search_fixture_catalog(db, clock(), q="no such title").total == 0
        status = source_status(db, RemotePilotFlags(offline_pilot_requested=True), clock())
        assert all(row.observations == row.fixture_verified_paths == 1 for row in status)
        assert all(not row.release.live_collection_enabled for row in status)
        assert_no_catalog_writes(db)
    clock.advance(timedelta(hours=24))
    with sessions() as db:
        assert search_fixture_catalog(db, clock()).total == 0


def test_old_fixture_cannot_advance_continuation(verified_storage, clock):
    _, sessions = verified_storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    first = page_for("jobicy").model_copy(update={"body": json.dumps(jobicy_page(JOBICY, cursor="next"))})
    assert run_fixture_page(sessions, first, clock=clock) == "committed"
    assert run_fixture_page(sessions, page_for("jobicy"), clock=clock) == "not_claimed"
    with sessions() as db:
        checkpoint = db.get(RemoteFeedCheckpoint, "jobicy")
        assert checkpoint.cursor == "next"
        second = page_for("jobicy", traversal_id=checkpoint.traversal_id, cursor="next", pages_committed=1)
    second = second.model_copy(update={"body": json.dumps(jobicy_page(dict(JOBICY, id=123457,
                                                                         url="https://jobicy.com/jobs/123457-next")))})
    assert run_fixture_page(sessions, second, clock=clock) == "committed"


def test_release_and_operator_boundary(verified_storage, monkeypatch):
    _, sessions = verified_storage
    app = FastAPI()
    app.include_router(router)
    app.state.sessions = sessions
    app.dependency_overrides[claims] = lambda: {"sub": "user_admin", "sid": "session", "scope": ["admin:jobs"]}
    client = TestClient(app)
    for flag in ("REMOTE_FEED_OFFLINE_PILOT_ENABLED", "REMOTE_FEED_COLLECTION_ENABLED", "REMOTE_FEED_PUBLICATION_ENABLED"):
        monkeypatch.setenv(flag, "false")
    assert client.get("/remote-feeds/status").status_code == 200
    assert client.get("/remote-feeds/pilot/jobs").status_code == 409
    monkeypatch.setenv("REMOTE_FEED_OFFLINE_PILOT_ENABLED", "true")
    admission = client.post("/remote-feeds/jobicy/offline-admission", json={"enabled": True, "expected_version": 0})
    assert admission.status_code == 200 and admission.json()["live_publication_enabled"] is False
    assert client.get("/remote-feeds/pilot/jobs").json()["total"] == 0
    execution = RemoteFeedExecution(sessions)
    assert execution.configure("weworkremotely", enabled=True, expected_version=0) == 1
    assert run_fixture_page(sessions, page_for("weworkremotely")) == "committed"
    assert verify_fixture(sessions, verification_for(sessions, "weworkremotely"))
    opening = client.get("/remote-feeds/pilot/jobs").json()["items"][0]
    detail_url = f"/remote-feeds/pilot/jobs/{opening['id']}"
    assert client.get(detail_url).json() == opening
    assert opening["fixture_only"]
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "true")
    assert client.get("/remote-feeds/pilot/jobs").status_code == 409
    assert client.get(detail_url).status_code == 409
    assert all(not row["release"]["live_publication_enabled"] for row in client.get("/remote-feeds/status").json())
    app.dependency_overrides[claims] = lambda: {"sub": "user_candidate", "sid": "session", "scope": ["user:request"]}
    assert client.get("/remote-feeds/status").status_code == 403
    assert client.get("/remote-feeds/pilot/jobs").status_code == 403
    assert client.get(detail_url).status_code == 403
    assert client.get(f"/jobs/{opening['id']}").status_code == 404


def test_complete_release_record_only_grants_review():
    now = datetime.now(UTC)
    evidence = {
        "source_id": "jobicy", "configuration_version": 1, "operator": "user_admin",
        "authorization_reference": "authorization", "target_environment": "staging", "permitted_fields": ["title"],
        "attribution_reference": "attribution", "application_policy_reference": "policy",
        "transport_review_reference": "transport", "worker_artifact_reference": "worker",
        "applied_migration_reference": "migration", "scheduler_owner": "operator", "rollback_rehearsal_reference": "rollback",
        "deduplication_reference": "dedup", "live_verification_reference": "live-probe", "proof_kind": "authorized_live_probe",
        "cadence_minutes": 60, "observed_listings": 1, "verified_application_paths": 1, "verified_at": now,
        "review_expires_at": now + timedelta(hours=1),
    }
    decision = assess_remote_release("jobicy", configuration_version=1, min_poll_minutes=60,
                                     permission_metadata={"approved_use": "live_release_review", "release_evidence": evidence}, now=now)
    assert decision.ready_for_review
    assert not decision.live_collection_enabled and not decision.live_publication_enabled


def test_live_candidate_publication_excludes_fixture_records(verified_storage, monkeypatch):
    import httpx
    from src.modules.job_search.providers import remote_feeds as adapters

    _, sessions = verified_storage
    execution = RemoteFeedExecution(sessions)
    execution.configure("jobicy", enabled=True, expected_version=0)
    assert run_fixture_page(sessions, page_for("jobicy")) == "committed"
    monkeypatch.setenv("REMOTE_FEED_OFFLINE_PILOT_ENABLED", "false")
    monkeypatch.setenv("REMOTE_FEED_COLLECTION_ENABLED", "true")
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "true")
    page = page_for("weworkremotely")
    monkeypatch.setattr(adapters, "safe_http_get", lambda url, **kwargs: httpx.Response(
        200, content=page.body.encode(), headers={"Content-Type": page.content_type},
        request=httpx.Request("GET", url),
    ))
    assert execution.run_live_page("weworkremotely") == "committed"
    app = FastAPI()
    app.include_router(router)
    app.state.sessions = sessions
    app.dependency_overrides[claims] = lambda: {"sub": "user_candidate", "sid": "session", "scope": ["user:request"]}
    client = TestClient(app)
    listing = client.get("/jobs", params={"source": "remote_feeds"}).json()
    assert listing["total"] == 1
    job = listing["items"][0]
    assert job["source_remote"] == "weworkremotely"
    assert job["verification_status"] == "unverified"
    assert job["canonical_url"].startswith("https://weworkremotely.com/")
    detail = client.get(f"/jobs/{job['id']}").json()
    assert detail["application_path_managed"] and detail["apply_url"] is None
    with sessions() as db:
        status = source_status(db, RemotePilotFlags(live_collection_requested=True, live_publication_requested=True),
                               datetime.now(UTC))
        live_source = next(item for item in status if item.source_id == "weworkremotely")
        assert live_source.live_collection_admitted and live_source.candidate_publication_admitted
        assert live_source.candidate_openings == 1
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "false")
    assert client.get("/jobs", params={"source": "remote_feeds"}).json()["total"] == 0
    assert client.get(f"/jobs/{job['id']}").status_code == 404


def test_india_search_checkpoints_preserve_browse_progress(verified_storage, monkeypatch):
    from importlib import import_module

    import httpx
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from hiristai_database.remote_feed_models import RemoteFeedIndiaCheckpoint
    from src.modules.job_search.providers import remote_feeds as adapters

    engine, sessions = verified_storage
    migration = import_module("hiristai_database.migrations.versions.0021_remote_feed_india")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
    monkeypatch.setenv("REMOTE_FEED_OFFLINE_PILOT_ENABLED", "false")
    monkeypatch.setenv("REMOTE_FEED_COLLECTION_ENABLED", "true")
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "true")
    requested = []

    def fetch(url, **kwargs):
        requested.append(httpx.URL(url))
        query = requested[-1].params
        if requested[-1].host == "jobicy.com":
            assert query["geo"] == "anywhere,apac"
            if query.get("cursor"):
                payload = jobicy_page(dict(JOBICY, id=123457, url="https://jobicy.com/jobs/123457-regional"))
            else:
                payload = jobicy_page(dict(JOBICY, jobGeo="Anywhere"), cursor="filtered-next")
        elif requested[-1].path.endswith("/search"):
            payload = {"jobs": [] if query["page"] == "3" else [HIMALAYAS]}
        else:
            payload = himalayas_page(HIMALAYAS, cursor="saved-browse")
        return httpx.Response(200, json=payload, headers={"Content-Type": "application/json"},
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(adapters, "safe_http_get", fetch)
    execution = RemoteFeedExecution(sessions)
    assert execution.run_live_page("himalayas") == "committed"
    for _ in range(3):
        assert execution.run_live_page("himalayas", india_targeted=True) == "committed"
    assert all(url.params["country"] == "IN" and url.params["timezone"] == "UTC+05:30" for url in requested[1:])
    with sessions() as db:
        browse = db.get(RemoteFeedCheckpoint, "himalayas")
        target = db.get(RemoteFeedIndiaCheckpoint, "himalayas")
        assert browse.cursor == "saved-browse" and browse.pages_committed == 1
        assert target.completed_at is not None and target.pages_committed == 3
        assert len(db.scalars(select(RemoteFeedObservation)).all()) == 1

    assert execution.run_live_page("himalayas", india_targeted=True) == "not_claimed"
    assert execution.run_live_page("jobicy", india_targeted=True) == "committed"
    assert execution.run_live_page("jobicy", india_targeted=True) == "committed"
    assert requested[-1].params["cursor"] == "filtered-next"
    with sessions() as db:
        assert db.get(RemoteFeedIndiaCheckpoint, "jobicy").completed_at is not None
        assert len(db.scalars(select(RemoteFeedObservation)).all()) == 3
        from src.modules.job_search.catalog.remote_feeds import candidate_rows

        assert len(db.scalars(candidate_rows(datetime.now(UTC))).all()) == 2
