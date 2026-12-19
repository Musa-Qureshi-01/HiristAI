from importlib import import_module
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hiristai_database.base import Base
from hiristai_database.job_models import Company, JobSource
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from src.modules.job_search.api import router
from src.modules.job_search.discovery import career_registry, ingestion
from src.modules.job_search.providers import generic_career
from src.modules.job_search.security import UnsafeUrlError
from src.modules.jobs import ingestion as legacy_ingestion
from src.modules.user.auth import claims

COMPANIES = "/admin/companies"
PERMISSION = {
    "official_domain_reference": "Employer registry record 7",
    "permission_reference": "Collection permission record 8",
    "ats_api_allowed": True,
}


@pytest.fixture
def registry():
    engine = sa.create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.state.sessions = sessionmaker(engine)
    token = {"scope": ["admin:jobs"], "sub": "user_operator", "sid": "sess_fixture"}
    app.dependency_overrides[claims] = lambda: token
    with TestClient(app) as client:
        yield client, app.state.sessions, token
    engine.dispose()


def add_company(client, **payload):
    response = client.post(COMPANIES, json={"name": "Example", "domain": "example.com", **payload})
    assert response.status_code == 201, response.text
    return response.json()


def test_company_management_reuses_operator_boundary_and_preserves_identity(registry):
    client, _, token = registry
    token["scope"] = ["user:request"]
    missing = uuid4()
    for method, path in (
        ("GET", ""), ("POST", ""), ("PUT", f"/{missing}"),
        ("POST", f"/{missing}/verify"), ("POST", f"/{missing}/pause"), ("POST", f"/{missing}/enable"),
    ):
        assert client.request(method, COMPANIES + path, json={}).status_code == 403
    token["scope"] = ["admin:jobs"]
    company = add_company(client, sectors=[" Fintech ", "Fintech", "SaaS"])
    assert company["sectors"] == ["Fintech", "SaaS"]
    assert company["registry_domain_configured"] is True
    assert company["accepts_india_applicants"] is False
    assert client.post(COMPANIES, json={"name": " EXAMPLE "}).status_code == 409
    assert client.post(COMPANIES, json={"name": "Other", "domain": "WWW.EXAMPLE.COM."}).status_code == 409
    path = f"{COMPANIES}/{company['id']}"
    assert client.put(path, json={"name": "Example Labs"}).json()["id"] == company["id"]
    assert client.get(COMPANIES, params={"q": "Labs"}).json()[0]["name"] == "Example Labs"
    assert client.post(path + "/pause").json()["enabled"] is False
    assert client.post(path + "/verify", json=PERMISSION).status_code == 409
    assert client.post(path + "/enable").json()["enabled"] is True


@pytest.mark.parametrize(("provider", "board", "api_host"), [
    ("greenhouse", "https://job-boards.greenhouse.io/example", "boards-api.greenhouse.io"),
    ("lever", "https://jobs.lever.co/example", "api.lever.co"),
    ("ashby", "https://jobs.ashbyhq.com/Example.ai", "api.ashbyhq.com"),
])
def test_confirmed_ats_replay_preserves_ids_and_collection_stays_off(registry, monkeypatch, provider, board, api_host):
    client, sessions, _ = registry
    company = add_company(client)

    def fetch(url, *, allowed_hosts, **_):
        request = httpx.Request("GET", url)
        assert request.url.host in allowed_hosts
        if request.url.host == api_host:
            return httpx.Response(200, request=request, json=[] if provider == "lever" else {"jobs": []})
        page = '<a href="/careers">Careers</a>' if url.endswith(".com/") else f'<a href="{board}">Open jobs</a>'
        return httpx.Response(200, request=request, text=page)

    monkeypatch.setattr(career_registry, "safe_http_get", fetch)
    path = f"{COMPANIES}/{company['id']}"
    first = client.post(path + "/verify", json={**PERMISSION, "india_technical_only": True}).json()
    second = client.post(path + "/verify", json=PERMISSION).json()
    assert first["source_id"] == second["source_id"]
    assert first["provider_type"] == provider
    assert first["configuration_version"] == second["configuration_version"] == 1
    assert second["source_eligible"] is True
    assert second["source_enabled"] is False
    assert second["india_technical_only"] is True
    enabled = client.put(path, json={"source_enabled": True}).json()
    assert enabled["source_enabled"] is True and enabled["source_eligible"] is True
    with sessions.begin() as db:
        source = db.scalar(sa.select(JobSource))
        assert source.config == {"company_name": "Example", "india_technical_only": True}
        assert source.permission_metadata["reference"] == PERMISSION["permission_reference"]
        for run in (ingestion.run_source_discovery, legacy_ingestion.run_source_discovery):
            assert run(db, source).error_message == "Company career collection is disabled."
    assert client.post(path + "/pause").json()["source_eligible"] is False
    assert client.post(path + "/enable").json()["source_enabled"] is False
    edited = client.put(path, json={"careers_url": "https://example.com/new-careers"}).json()
    assert edited["source_id"] == first["source_id"]
    assert edited["source_eligible"] is False


def test_pending_ashby_hint_preserves_dotted_token_without_enabling_source(registry):
    client, sessions, _ = registry
    company = add_company(client)
    path = f"{COMPANIES}/{company['id']}"

    assert client.put(path, json={"provider_type": "lever", "board_token_or_url": "Example.ai"}).status_code == 422
    assert client.put(path, json={"provider_type": "ashby", "board_token_or_url": "Example..ai"}).status_code == 422
    response = client.put(path, json={
        "provider_type": "ashby", "board_token_or_url": "https://jobs.ashbyhq.com/Example.ai/",
    })
    assert response.status_code == 200
    pending = client.get(COMPANIES).json()[0]
    assert pending["career_validation"]["source_hint"] == {"provider": "ashby", "token": "Example.ai"}
    assert pending["career_source_status"] == "pending_adapter"
    assert pending["source_id"] is None and pending["source_enabled"] is False
    with sessions() as db:
        assert db.scalar(sa.select(sa.func.count()).select_from(JobSource)) == 0


def test_pending_and_quarantine_never_activate(registry, monkeypatch):
    client, _, _ = registry
    company = add_company(client, careers_url="https://example.com/careers")
    path = f"{COMPANIES}/{company['id']}"
    monkeypatch.setattr(career_registry, "safe_http_get", lambda *_a, **_kw: pytest.fail("fetch lacks authorization"))
    missing = client.post(path + "/verify", json={"india_technical_only": True}).json()
    assert missing["career_validation"]["reason"] == "domain_or_permission_evidence_missing"
    assert missing["source_id"] is None and missing["source_enabled"] is False

    client.put(path, json={"careers_url": "https://jobs.lever.co.lookalike.com/example"})
    bad = client.post(path + "/verify", json=PERMISSION).json()
    assert bad["career_source_status"] == "quarantined"
    assert bad["source_id"] is None

    client.put(path, json={"careers_url": "https://example.com/careers"})
    monkeypatch.setattr(career_registry, "safe_http_get", lambda url, **_: httpx.Response(
        200, request=httpx.Request("GET", url), text="<p>Official custom jobs page</p>",
    ))
    custom = client.post(path + "/verify", json=PERMISSION).json()
    assert custom["career_validation"]["reason"] == "generic_extraction_required"
    assert custom["source_eligible"] is False

    def blocked(*_, **__):
        raise UnsafeUrlError("redirect denied")

    monkeypatch.setattr(career_registry, "safe_http_get", blocked)
    redirected = client.post(path + "/verify", json=PERMISSION).json()
    assert redirected["career_validation"]["reason"] == "destination_policy_denied"


def test_metadata_scope_is_saved_without_permission_or_source(registry, monkeypatch):
    client, sessions, _ = registry
    company = add_company(client, provider_type="lever", board_token_or_url="example")
    path = f"{COMPANIES}/{company['id']}"
    saved = client.put(path, json={"metadata_only": True}).json()
    assert saved["metadata_only"] and saved["career_source_status"] == "pending_adapter"
    assert saved["career_validation"]["source_hint"]["token"] == "example"

    monkeypatch.setattr(career_registry, "safe_http_get", lambda *_a, **_kw: pytest.fail("permission missing"))
    pending = client.post(path + "/verify", json={}).json()
    assert pending["metadata_only"] and pending["source_id"] is None
    assert pending["career_source_status"] == "pending_adapter" and not pending["source_enabled"]
    with sessions() as db:
        assert db.scalar(sa.select(JobSource)) is None


def test_official_redirect_confirms_board_only_with_permission_and_matching_hint(registry, monkeypatch):
    client, _, _ = registry
    company = add_company(
        client, careers_url="https://example.com/jobs", provider_type="lever", board_token_or_url="other",
    )
    path = f"{COMPANIES}/{company['id']}"
    calls = []

    def fetch(url, *, allowed_hosts, **_):
        calls.append(url)
        if url == "https://example.com/jobs":
            if "jobs.lever.co" not in allowed_hosts:
                raise UnsafeUrlError("redirect denied")
            return httpx.Response(200, request=httpx.Request("GET", "https://jobs.lever.co/example"))
        assert allowed_hosts == frozenset({"api.lever.co"})
        return httpx.Response(200, request=httpx.Request("GET", url), json=[])

    monkeypatch.setattr(career_registry, "safe_http_get", fetch)
    restricted = client.post(path + "/verify", json={**PERMISSION, "ats_api_allowed": False}).json()
    assert restricted["source_id"] is None
    assert calls == ["https://example.com/jobs"]
    mismatch = client.post(path + "/verify", json=PERMISSION).json()
    assert mismatch["career_validation"]["reason"] == "ats_board_hint_mismatch"
    assert mismatch["source_id"] is None
    assert client.put(path, json={"provider_type": "lever", "board_token_or_url": "example"}).status_code == 200
    assert client.post(path + "/verify", json=PERMISSION).json()["source_eligible"] is True


def migration(name):
    return import_module(f"hiristai_database.migrations.versions.{name}")


def test_official_generic_configuration_is_probed_versioned_and_kept_disabled(registry, monkeypatch):
    client, sessions, _ = registry
    company = add_company(client, careers_url="https://example.com/careers")
    path = f"{COMPANIES}/{company['id']}/verify"
    html = '<span id="total">1</span><div class="row"><h2>Engineer</h2><a href="/jobs/1">View</a></div>'

    def page(url, **_):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    monkeypatch.setattr(career_registry, "safe_http_get", page)
    monkeypatch.setattr(generic_career, "safe_http_get", page)
    assert client.post(path, json=PERMISSION).json()["career_source_status"] == "pending_adapter"
    strategy = {"kind": "html", "rows": ".row", "title": "h2", "url": "a", "total": "#total"}
    payload = {**PERMISSION, "generic_extraction": {"strategies": [strategy]}}
    first = client.post(path, json=payload).json()
    assert first["provider_type"] == "generic_career"
    assert first["source_eligible"] and not first["source_enabled"]
    second = client.post(path, json=payload).json()
    assert second["configuration_version"] == first["configuration_version"]
    changed = {**strategy, "location": ".unpopulated"}
    third = client.post(path, json={**payload, "generic_extraction": {"strategies": [changed]}}).json()
    assert third["configuration_version"] == first["configuration_version"] + 1
    assert client.post(path, json={
        **payload, "expected_configuration_version": first["configuration_version"],
    }).status_code == 409
    bad = {**strategy, "rows": "#"}
    denied = client.post(path, json={**payload, "generic_extraction": {"strategies": [bad]}}).json()
    assert denied["career_source_status"] == "quarantined" and not denied["source_eligible"]
    with sessions() as db:
        source = db.scalar(sa.select(JobSource))
        assert not source.enabled and source.validation_state == "quarantined"


def test_general_board_keeps_its_owner_and_concurrent_company_edit_invalidates_probe(registry, monkeypatch):
    client, sessions, _ = registry
    company = add_company(client, careers_url="https://example.com/jobs")
    path = f"{COMPANIES}/{company['id']}"
    with sessions.begin() as db:
        db.add(JobSource(name="Original", provider_type="lever", board_token_or_url="Example"))

    def detected(*_args, **_kwargs):
        return career_registry.CareerValidation("validated", "ok", "https://example.com/jobs", ("lever", "example"))

    monkeypatch.setattr("src.modules.job_search.api.company_routes.validate_career_source", detected)
    duplicate = client.post(path + "/verify", json=PERMISSION).json()
    assert duplicate["career_validation"]["reason"] == "ats_board_already_registered"
    assert duplicate["source_id"] is None
    with sessions.begin() as db:
        assert db.scalar(sa.select(JobSource)).source_kind == "general"

    def concurrent_edit(*args, **kwargs):
        with sessions.begin() as db:
            db.scalar(sa.select(Company)).careers_url = "https://example.com/updated"
        return detected(*args, **kwargs)

    monkeypatch.setattr("src.modules.job_search.api.company_routes.validate_career_source", concurrent_edit)
    assert client.post(path + "/verify", json=PERMISSION).status_code == 409


def test_registry_migrations_preserve_existing_ids_and_seed_replays():
    engine = sa.create_engine("sqlite://")
    existing_company, existing_job, existing_source = uuid4(), uuid4(), uuid4()
    phase12 = migration("0012_company_directory")
    phase13 = migration("0013_career_source_registry")
    phase14 = migration("0014_company_source_execution")
    phase15 = migration("0015_company_listing_lifecycle")
    with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
        migration("0004_jobs_discovery_intelligence").upgrade()
        db.execute(sa.text("INSERT INTO companies (id,name,normalized_name) VALUES (:id,'TCS','tcs')"), {"id": existing_company.hex})
        db.execute(sa.text("INSERT INTO job_sources (id,name,provider_type,board_token_or_url,region) VALUES (:id,'Old','lever','old','global')"), {"id": existing_source.hex})
        db.execute(sa.text("""
            INSERT INTO jobs (id, company_id, company_name, title, normalized_title, canonical_url,
                             content_hash, fingerprint, description_text, ghost_risk_signals, skills, qualifications)
            VALUES (:id,:company,'TCS','Engineer','engineer','https://example.com/1','x','x','Engineer','[]','[]','[]')
        """), {"id": existing_job.hex, "company": existing_company.hex})
        db.execute(sa.text("""
            INSERT INTO job_source_mappings (id, job_id, source_id, external_id, source_url, raw_hash)
            VALUES (:id,:job,:source,'old-1','https://example.com/1','x')
        """), {"id": uuid4().hex, "job": existing_job.hex, "source": existing_source.hex})
        event = f'{{"job_id":"{existing_job}","source_id":"{existing_source}"}}'
        db.execute(sa.text("""
            INSERT INTO outbox_events (id, aggregate_type, aggregate_id, event_type, payload, idempotency_key)
            VALUES (:id,'job',:job,'job.discovered',:payload,'original-key')
        """), {"id": uuid4().hex, "job": str(existing_job), "payload": event})
        phase12.upgrade()
        before = db.execute(sa.text("SELECT id, normalized_name FROM companies ORDER BY normalized_name")).all()
        phase12.seed_companies(db, sa.JSON())
        assert db.execute(sa.text("SELECT id, normalized_name FROM companies ORDER BY normalized_name")).all() == before
        assert len(before) == 24
        phase13.upgrade()
        phase14.upgrade()
        phase15.upgrade()
        with Session(db) as session:
            assert session.get(Company, existing_company).sectors == ["IT Services", "Consulting"]
            assert session.get(JobSource, existing_source).source_kind == "general"
        assert db.execute(sa.text("SELECT id, company_id FROM jobs")).one() == (existing_job.hex, existing_company.hex)
        assert db.execute(sa.text("SELECT job_id, source_id FROM job_source_mappings")).one() == (existing_job.hex, existing_source.hex)
        assert db.scalar(sa.text("SELECT payload FROM outbox_events")) == event
        assert db.execute(sa.text("SELECT presence_active, consecutive_absences FROM job_source_mappings")).one() == (1, 0)
        assert db.scalar(sa.text("SELECT india_eligibility FROM jobs")) == "unknown"
        db.execute(sa.text("UPDATE job_source_mappings SET consecutive_absences = 1"))
        with pytest.raises(RuntimeError, match="forward recovery"):
            phase15.downgrade()
        db.execute(sa.text("UPDATE job_source_mappings SET consecutive_absences = 0"))
        phase15.downgrade()
        assert db.scalar(sa.text("SELECT COUNT(*) FROM company_source_executions")) == 0
        db.execute(sa.text("""
            INSERT INTO company_source_executions (source_id, next_due_at, configuration_version)
            VALUES (:id, '2026-12-08 00:00:00', 1)
        """), {"id": existing_source.hex})
        with pytest.raises(RuntimeError, match="forward recovery"):
            phase14.downgrade()
        db.execute(sa.text("DELETE FROM company_source_executions"))
        phase14.downgrade()
        db.execute(sa.text("UPDATE companies SET registry_domain_key = 'example.com' WHERE id = :id"), {"id": existing_company.hex})
        with pytest.raises(RuntimeError, match="forward recovery"):
            phase13.downgrade()
        db.execute(sa.text("UPDATE companies SET registry_domain_key = NULL WHERE id = :id"), {"id": existing_company.hex})
        phase13.downgrade()
        assert db.scalar(sa.text("SELECT normalized_name FROM companies WHERE id = :id"), {"id": existing_company.hex}) == "tcs"
