"""Offline remote eligibility, opening identity and application evidence tests."""

import json
from datetime import UTC, datetime, timedelta
from importlib import import_module

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from hiristai_database.remote_feed_models import (
    RemoteFeedObservation,
    RemoteFeedOpening,
    RemoteFeedVerificationCheck,
)
from sqlalchemy import select
from src.modules.job_search import security
from src.modules.job_search.discovery.remote_eligibility import assess_remote_india
from src.modules.job_search.discovery.remote_execution import RemoteFeedExecution
from src.modules.job_search.providers.registry import get_remote_feed_provider
from src.modules.job_search.tests.test_remote_execution import (
    assert_no_catalog_writes,
    count,
    execute,
)
from src.modules.job_search.tests.test_remote_execution import (
    clock as clock,  # noqa: PLC0414 - pytest fixture reuse
)
from src.modules.job_search.tests.test_remote_execution import (
    storage as storage,  # noqa: PLC0414 - pytest fixture reuse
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
from src.modules.job_search.verification.jobspy_evidence import PageFixture
from src.modules.job_search.verification.remote_evidence import verify_remote_fixture
from src.modules.job_search.verification.remote_verification import (
    RemoteFeedVerification,
    offline_selection,
    review_candidates,
)

NOW = datetime(2026, 12, 19, tzinfo=UTC)
EMPLOYER = "https://careers.example.com/jobs/software-engineer-123"
HOSTS = frozenset({"careers.example.com"})
APPLICATION_FORM = '<form id="application-form" method="post"><input name="first_name"><input type="email" name="email"><input name="resume" type="file"><button type="submit">Submit application</button></form>'
M3 = import_module("hiristai_database.migrations.versions.0020_remote_feed_verification")


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch):
    monkeypatch.setattr(security, "_resolve_host_ips", lambda _host, _port: ("93.184.216.34",))


def posting(source, **changes):
    adapter = get_remote_feed_provider(source)
    if source == "himalayas":
        raw = adapter.parse_posting(dict(HIMALAYAS, **changes))
    elif source == "jobicy":
        raw = adapter.parse_posting(dict(dict(JOBICY, jobTitle="Software Engineer"), **changes))
    elif source == "remoteok":
        raw = adapter.parse_posting(dict(REMOTEOK, **changes))
    else:
        raw = adapter.parse_posting({
            "guid": "https://weworkremotely.com/remote-jobs/example-software-engineer",
            "link": "https://weworkremotely.com/remote-jobs/example-software-engineer?utm_source=rss",
            "title": "Example Company: Software Engineer", "region": "Anywhere in the World",
            "country": "US", "description": "<p>Build software</p>", **changes,
        })
    return raw


def data(raw, *, geo="India", req="REQ-123", same_as=None, title=None, company=None, expiry=None):
    result = {
        "@type": "JobPosting", "title": title or raw.title,
        "hiringOrganization": {"@type": "Organization", "name": company or raw.company_name},
        "jobLocationType": "TELECOMMUTE",
        "applicantLocationRequirements": {"@type": "Country", "name": geo},
    }
    if req is not None:
        result["identifier"] = {"value": req}
    if same_as is not None:
        result["sameAs"] = same_as
    if expiry is not None:
        result["validThrough"] = expiry
    return result


def html_page(url, job_data, *, href=None, form=False, redirects=(), status=200, extra=""):
    link = f'<a data-job-apply href="{href}">Apply now</a>' if href else ""
    body = '<html><main><script type="application/ld+json">' + json.dumps(job_data) + "</script>" + link + (APPLICATION_FORM if form else "") + extra + "</main></html>"
    return PageFixture(url, body, status=status, redirects=redirects)


def fixture_pages(source, raw, *, employer_url=EMPLOYER, req="REQ-123", geography="India", form=True):
    href = raw.apply_url if source == "remoteok" else employer_url
    redirects = () if href == employer_url else (employer_url,)
    return {
        "listing": html_page(raw.source_url, data(raw, geo=geography, same_as=employer_url), href=href),
        "employer": html_page(employer_url, data(raw, geo=geography, req=req), form=form),
        "application": html_page(employer_url, data(raw, geo=geography, req=req), form=form, redirects=redirects),
        "employer_hosts": frozenset({employer_url.split("/")[2]}),
    }


@pytest.mark.parametrize("countries,offsets,expected", [
    (["India"], [5.5], "eligible"),
    ([], [], "eligible"),
    (["India"], [8], "ineligible"),
    (["US"], [5.5], "ineligible"),
    (["India"], None, "unknown"),
    (None, [5.5], "unknown"),
    (["France", "Germany"], [], "ineligible"),
])
def test_himalayas_india_and_ist_requirements(countries, offsets, expected):
    raw = posting("himalayas", locationRestrictions=countries, timezoneRestrictions=offsets)
    assert assess_remote_india("himalayas", raw)["status"] == expected


@pytest.mark.parametrize("source,field,geo,expected", [
    ("jobicy", "jobGeo", "India, Philippines", "eligible"),
    ("jobicy", "jobGeo", "APAC", "unknown"),
    ("jobicy", "jobGeo", "Anywhere", "eligible"),
    ("jobicy", "jobGeo", "United States, Canada", "ineligible"),
    ("remoteok", "location", "Asia", "unknown"),
    ("remoteok", "location", "", "unknown"),
    ("remoteok", "location", "UK Only", "ineligible"),
    ("remoteok", "location", "Worldwide except India", "ineligible"),
    ("weworkremotely", "region", "Anywhere in the World", "eligible"),
    ("weworkremotely", "region", "", "unknown"),
    ("weworkremotely", "region", "Europe Only", "ineligible"),
])
def test_provider_geography_does_not_treat_remote_as_india_eligible(source, field, geo, expected):
    assert assess_remote_india(source, posting(source, **{field: geo}))["status"] == expected


def test_description_conflict_and_work_authorization_evidence():
    raw = posting("himalayas", description="Must be based in Canada. No visa sponsorship. Relocation support is available.")
    evidence = assess_remote_india("himalayas", raw)
    assert evidence["status"] == "unknown"
    assert evidence["reason"] == "conflicting_eligibility_evidence"
    assert evidence["description"]["visa_sponsorship"]["status"] == "no"
    assert evidence["description"]["relocation"]["status"] == "yes"
    raw = posting("jobicy", jobGeo="Anywhere", jobDescription="Must be authorized to work in the United States.")
    evidence = assess_remote_india("jobicy", raw)
    assert evidence["status"] == "unknown"
    assert evidence["foreign_work_authorization"] is True


@pytest.mark.parametrize("source", ["himalayas", "jobicy", "remoteok", "weworkremotely"])
def test_all_four_verified_application_paths_preserve_provider_links(source):
    raw = posting(source)
    evidence = verify_remote_fixture(source, raw, now=NOW, **fixture_pages(source, raw))
    assert evidence.listing_status == evidence.application_status == "verified"
    assert evidence.eligibility["status"] == "eligible"
    assert evidence.identity.requisition_id == "REQ-123"
    assert evidence.identity.url == EMPLOYER
    assert evidence.candidate_url == (raw.apply_url if source in {"himalayas", "remoteok"} else raw.source_url)
    assert evidence.application_target == EMPLOYER


def test_successful_http_without_job_identity_cannot_verify():
    raw = posting("jobicy")
    result = verify_remote_fixture("jobicy", raw, now=NOW, listing=PageFixture(raw.source_url, "<h1>Software Engineer</h1>"))
    assert result.listing_status == "unconfirmed"
    assert result.application_status == "unconfirmed"
    assert result.candidate_url is None


def test_wwr_url_shaped_guid_cannot_be_rebound_to_another_listing():
    raw = posting("weworkremotely", guid="https://weworkremotely.com/remote-jobs/another-job")
    result = verify_remote_fixture("weworkremotely", raw, now=NOW, **fixture_pages("weworkremotely", raw))
    assert result.listing_status == "unconfirmed"
    assert result.listing_reason == "invalid_source_listing"


def test_source_attribution_and_link_policy_are_required():
    raw = posting("jobicy")
    raw.raw_metadata["source_attribution"] = "Unrelated board"
    result = verify_remote_fixture("jobicy", raw, now=NOW, **fixture_pages("jobicy", raw))
    assert result.listing_status == "unconfirmed"
    assert result.candidate_url is None


def test_form_required_and_no_job_title_only_verification():
    raw = posting("himalayas")
    result = verify_remote_fixture("himalayas", raw, now=NOW, **fixture_pages("himalayas", raw, form=False))
    assert result.listing_status == "verified"
    assert result.application_status == "unconfirmed"
    assert result.candidate_url is None
    assert result.identity is not None


def test_disabled_application_fields_or_submit_control_do_not_verify():
    raw = posting("jobicy")
    pages = fixture_pages("jobicy", raw, form=False)
    pages["application"] = html_page(EMPLOYER, data(raw), extra=(
        '<form id="application-form"><input name="first_name"><input type="email" name="email" disabled>'
        '<button type="submit" disabled>Submit</button></form>'
    ))
    result = verify_remote_fixture("jobicy", raw, now=NOW, **pages)
    assert result.application_status == "unconfirmed"
    assert result.candidate_url is None


def test_jobicy_fragment_is_provider_mediated():
    raw = posting("jobicy")
    fixture = html_page(raw.source_url, data(raw), href="#job-application")
    evidence = verify_remote_fixture("jobicy", raw, now=NOW, listing=fixture)
    assert evidence.listing_status == "verified"
    assert evidence.application_status == "provider_mediated"
    assert evidence.candidate_url is None


def test_remoteok_apply_redirect_loop_is_provider_mediated():
    raw = posting("remoteok")
    listing = html_page(raw.source_url, data(raw), href=raw.apply_url)
    application = html_page(raw.source_url, data(raw), redirects=(raw.source_url,))
    result = verify_remote_fixture("remoteok", raw, now=NOW, listing=listing, application=application)
    assert result.application_status == "provider_mediated"
    assert result.candidate_url is None


def test_wwr_registration_gate_remains_blocked():
    raw = posting("weworkremotely")
    listing = html_page(raw.source_url, data(raw), href="/job-seekers/account/register")
    result = verify_remote_fixture("weworkremotely", raw, now=NOW, listing=listing)
    assert result.application_status == "blocked"
    assert result.candidate_url is None


def test_wwr_locked_apply_control_detects_registration_gate():
    raw = posting("weworkremotely")
    listing = html_page(raw.source_url, data(raw), extra=(
        '<a class="apply-btn--locked" href="/job-seekers/account/register">Create an account to apply</a>'
    ))
    result = verify_remote_fixture("weworkremotely", raw, now=NOW, listing=listing)
    assert result.application_status == "blocked"


@pytest.mark.parametrize("status", [401, 403, 429])
def test_blocked_listing_never_creates_identity(status):
    raw = posting("himalayas")
    evidence = verify_remote_fixture("himalayas", raw, now=NOW, listing=PageFixture(raw.source_url, status=status))
    assert evidence.listing_status == "blocked"
    assert evidence.identity is None


@pytest.mark.parametrize("target", ["http://careers.example.com/jobs/123", "https://127.0.0.1/jobs/123", "https://evil.example.com/jobs/123"])
def test_unsafe_or_unapproved_application_redirect_is_rejected(target):
    raw = posting("remoteok")
    pages = fixture_pages("remoteok", raw)
    pages["application"] = PageFixture(target, redirects=(target,))
    evidence = verify_remote_fixture("remoteok", raw, now=NOW, **pages)
    assert evidence.application_status == "unconfirmed"
    assert evidence.candidate_url is None


def test_expired_source_and_expired_listing_metadata():
    raw = posting("himalayas", expiryDate=int((NOW - timedelta(seconds=1)).timestamp()))
    assert verify_remote_fixture("himalayas", raw, now=NOW).listing_status == "expired"
    raw = posting("jobicy")
    listing = html_page(raw.source_url, data(raw, expiry="2026-12-18T23:00:00Z"))
    assert verify_remote_fixture("jobicy", raw, now=NOW, listing=listing).listing_status == "expired"


def test_listing_404_after_unrelated_redirect_is_not_closure():
    raw = posting("jobicy")
    target = "https://jobicy.com/jobs/another-job"
    result = verify_remote_fixture("jobicy", raw, now=NOW, listing=PageFixture(target, status=404, redirects=(target,)))
    assert result.listing_status == "unconfirmed"
    assert verify_remote_fixture("jobicy", raw, now=NOW,
                                 listing=PageFixture(raw.source_url, status=410)).listing_status == "expired"


def test_mismatched_employer_requisition_cannot_verify_application():
    raw = posting("jobicy")
    pages = fixture_pages("jobicy", raw)
    pages["application"] = html_page(EMPLOYER, data(raw, req="DIFFERENT"), form=True)
    result = verify_remote_fixture("jobicy", raw, now=NOW, **pages)
    assert result.application_status == "ambiguous"
    assert result.candidate_url is None


def test_conflicting_provider_and_employer_geography_cannot_merge():
    raw = posting("jobicy", jobGeo="USA")
    result = verify_remote_fixture("jobicy", raw, now=NOW, **fixture_pages("jobicy", raw))
    assert result.eligibility["status"] == "unknown"
    assert result.identity is None


def test_employer_description_cannot_override_source_eligibility_evidence():
    raw = posting("jobicy", jobGeo="India")
    pages = fixture_pages("jobicy", raw)
    conflicting = data(raw)
    conflicting["description"] = "Candidates must reside in Canada."
    pages["employer"] = html_page(EMPLOYER, conflicting, form=True)
    result = verify_remote_fixture("jobicy", raw, now=NOW, **pages)
    assert result.eligibility["status"] == "unknown"
    assert result.eligibility["employer_description"]["explicit_negative"] is True
    assert result.identity is None


def test_employer_blocked_or_closed_page_cannot_be_bypassed_with_supplied_application_fixture():
    raw = posting("jobicy")
    pages = fixture_pages("jobicy", raw)
    pages["employer"] = PageFixture(EMPLOYER, status=403)
    blocked = verify_remote_fixture("jobicy", raw, now=NOW, **pages)
    assert blocked.application_status == "blocked"
    pages["employer"] = PageFixture(EMPLOYER, status=410)
    closed = verify_remote_fixture("jobicy", raw, now=NOW, **pages)
    assert closed.listing_status == "expired"
    assert closed.candidate_url is None


def test_unapproved_intermediate_redirect_and_form_target_fail_verification():
    raw = posting("remoteok")
    pages = fixture_pages("remoteok", raw)
    pages["application"] = html_page(EMPLOYER, data(raw), form=True,
                                     redirects=("https://evil.example.com/intermediate", EMPLOYER))
    assert verify_remote_fixture("remoteok", raw, now=NOW, **pages).candidate_url is None
    pages = fixture_pages("remoteok", raw, form=False)
    pages["application"] = html_page(EMPLOYER, data(raw), redirects=(EMPLOYER,), extra=(
        '<form id="application-form" action="https://evil.example.com/apply">'
        '<input name="first_name"><input type="email" name="email"><button type="submit">Submit</button></form>'
    ))
    result = verify_remote_fixture("remoteok", raw, now=NOW, **pages)
    assert result.application_status == "unconfirmed"


def test_generic_application_form_is_not_job_specific():
    raw = posting("jobicy")
    pages = fixture_pages("jobicy", raw)
    target = "https://careers.example.com/apply"
    pages["listing"] = html_page(raw.source_url, data(raw, same_as=EMPLOYER), href=target)
    pages["application"] = html_page(target, data(raw), form=True)
    result = verify_remote_fixture("jobicy", raw, now=NOW, **pages)
    assert result.application_status == "ambiguous"
    assert result.candidate_url is None


def test_known_ats_job_specific_apply_path_is_verified_without_rewriting_provider_link():
    raw = posting("weworkremotely")
    url = "https://jobs.lever.co/example/5e5fa851-8ca4-4b6e-b23d-4686f6bdae3f"
    target = f"{url}/apply"
    result = verify_remote_fixture(
        "weworkremotely", raw, now=NOW,
        listing=html_page(raw.source_url, data(raw, same_as=url), href=target),
        employer=html_page(url, data(raw)),
        application=html_page(target, data(raw), form=True),
        employer_hosts=frozenset({"jobs.lever.co"}),
    )
    assert result.application_status == "verified"
    assert result.identity.url == url
    assert result.candidate_url == raw.source_url


@pytest.fixture
def verified_storage(storage):
    engine, sessions = storage
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        M3.upgrade()
    return engine, sessions


def stage(sessions, clock, source, raw_changes=None):
    changes = raw_changes or {}
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure(source, enabled=True, expected_version=0)
    if source == "himalayas":
        payload = himalayas_page(dict(HIMALAYAS, **changes))
    elif source == "jobicy":
        payload = jobicy_page(dict(dict(JOBICY, jobTitle="Software Engineer"), **changes))
    elif source == "remoteok":
        payload = [REMOTEOK_NOTICE, dict(REMOTEOK, **changes)]
    else:
        payload = rss(rss_item(**changes))
    assert execute(execution, source, payload) == "committed"
    with sessions() as db:
        row = db.scalar(select(RemoteFeedObservation).where(RemoteFeedObservation.source_id == source))
        from src.modules.job_search.providers.contracts import RawJobPosting
        return row.id, RawJobPosting.model_validate(row.payload)


def check(service, sessions, source, observation_id, raw, **kwargs):
    pages = fixture_pages(source, raw, **kwargs)
    check_id = service.check_fixture(observation_id, **pages)
    assert check_id is not None
    with sessions() as db:
        row = db.get(RemoteFeedVerificationCheck, check_id)
        assert row.application_status == "verified"
        return row.opening_id, check_id


def test_four_providers_merge_only_on_verified_same_employer_opening_and_fallback(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    openings = []
    observations = []
    for source in ("himalayas", "jobicy", "remoteok", "weworkremotely"):
        observation, raw = stage(sessions, clock, source)
        opening, _ = check(service, sessions, source, observation, raw)
        openings.append(opening)
        observations.append((source, observation, raw))
    assert len(set(openings)) == 1
    with sessions() as db:
        assert count(db, RemoteFeedOpening) == 1
        assert count(db, RemoteFeedVerificationCheck) == 4
        chosen = offline_selection(db, openings[0], now=clock())
        assert chosen.source_id == "weworkremotely"
        assert chosen.candidate_url == observations[-1][2].source_url
        assert_no_catalog_writes(db)

    # Closing one listing does not close the same verified opening's other paths.
    source, observation, raw = observations[-1]
    assert service.check_fixture(observation, listing=PageFixture(raw.source_url, status=410))
    with sessions() as db:
        chosen = offline_selection(db, openings[0], now=clock())
        assert chosen.source_id == "remoteok"
        assert chosen.candidate_url == observations[-2][2].apply_url
    clock.advance(timedelta(hours=24))
    with sessions() as db:
        assert offline_selection(db, openings[0], now=clock()) is None


def test_same_company_title_is_review_candidate_not_automatic_merge(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    first, raw1 = stage(sessions, clock, "himalayas")
    second, raw2 = stage(sessions, clock, "jobicy")
    a, first_check = check(service, sessions, "himalayas", first, raw1, req="REQ-A")
    b, _ = check(service, sessions, "jobicy", second, raw2,
                 employer_url="https://careers.example.com/jobs/software-engineer-456", req="REQ-B")
    assert a != b
    with sessions() as db:
        assert review_candidates(db, first_check) == [second]
        assert count(db, RemoteFeedOpening) == 2


def test_same_requisition_with_different_verified_geography_is_not_merged(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    first, raw1 = stage(sessions, clock, "himalayas")
    second, raw2 = stage(sessions, clock, "jobicy")
    a, _ = check(service, sessions, "himalayas", first, raw1, geography="India")
    b, _ = check(service, sessions, "jobicy", second, raw2, geography="Worldwide")
    assert a != b


def test_url_without_requisition_can_merge_only_on_verified_exact_employer_url(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    first, raw1 = stage(sessions, clock, "himalayas")
    second, raw2 = stage(sessions, clock, "jobicy")
    a, _ = check(service, sessions, "himalayas", first, raw1, req=None)
    b, _ = check(service, sessions, "jobicy", second, raw2, req=None)
    assert a == b


def test_requisition_alias_url_is_retained_as_same_opening_evidence(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    first, raw1 = stage(sessions, clock, "himalayas")
    second, raw2 = stage(sessions, clock, "jobicy")
    third, raw3 = stage(sessions, clock, "remoteok")
    alias = "https://careers.example.com/jobs/software-engineer-456"
    a, _ = check(service, sessions, "himalayas", first, raw1)
    b, _ = check(service, sessions, "jobicy", second, raw2, employer_url=alias)
    c, _ = check(service, sessions, "remoteok", third, raw3, employer_url=alias, req=None)
    assert a == b == c


def test_changed_identity_quarantines_source_instead_of_rebinding(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "himalayas")
    opening, _ = check(service, sessions, "himalayas", observation, raw)
    changed = service.check_fixture(observation, **fixture_pages(
        "himalayas", raw, employer_url="https://careers.example.com/jobs/different-456", req="DIFFERENT",
    ))
    with sessions() as db:
        record = db.get(RemoteFeedVerificationCheck, changed)
        assert record.opening_id == opening
        assert record.application_status == "ambiguous"
        assert record.evidence["match"] == "identity_changed"
        assert offline_selection(db, opening, now=clock()) is None


def test_disable_fences_tickets_and_invalidates_fresh_path(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "jobicy")
    opening, _ = check(service, sessions, "jobicy", observation, raw)
    ticket = service.begin(observation)
    execution = RemoteFeedExecution(sessions, clock=clock)
    assert execution.configure("jobicy", enabled=False, expected_version=1) == 2
    assert service.finish_fixture(ticket, **fixture_pages("jobicy", raw)) is None
    with sessions() as db:
        assert offline_selection(db, opening, now=clock()) is None


def test_new_observation_invalidates_old_verification_ticket_and_selection(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "jobicy")
    opening, _ = check(service, sessions, "jobicy", observation, raw)
    ticket = service.begin(observation)
    clock.advance(timedelta(hours=1))
    execution = RemoteFeedExecution(sessions, clock=clock)
    assert execute(execution, "jobicy", jobicy_page(dict(JOBICY, jobTitle="Software Engineer"))) == "committed"
    assert service.finish_fixture(ticket, **fixture_pages("jobicy", raw)) is None
    with sessions() as db:
        assert offline_selection(db, opening, now=clock()) is None


def test_source_block_cooldown_and_no_verified_fallback_to_same_blocked_path(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "himalayas")
    opening, _ = check(service, sessions, "himalayas", observation, raw)
    assert service.check_fixture(observation, listing=PageFixture(raw.source_url, status=403))
    assert service.begin(observation) is None
    with sessions() as db:
        assert offline_selection(db, opening, now=clock()) is None
    clock.advance(timedelta(hours=1))
    assert service.begin(observation) is not None


def test_two_tickets_for_same_observation_cannot_overwrite_newer_evidence(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "jobicy")
    first = service.begin(observation)
    second = service.begin(observation)
    assert service.finish_fixture(first, **fixture_pages("jobicy", raw)) is not None
    assert service.finish_fixture(second, listing=PageFixture(raw.source_url, status=410)) is None
    with sessions() as db:
        assert count(db, RemoteFeedVerificationCheck) == 1


def test_schedule_of_expiry_invalidates_fresh_selection_without_new_check(verified_storage, clock):
    _, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "himalayas", {"expiryDate": int((clock() + timedelta(minutes=30)).timestamp())})
    opening, _ = check(service, sessions, "himalayas", observation, raw)
    with sessions() as db:
        assert offline_selection(db, opening, now=clock()) is not None
    clock.advance(timedelta(minutes=30))
    with sessions() as db:
        assert offline_selection(db, opening, now=clock()) is None


def test_verification_migration_refuses_rollback_after_history(verified_storage, clock):
    engine, sessions = verified_storage
    service = RemoteFeedVerification(sessions, clock=clock)
    observation, raw = stage(sessions, clock, "jobicy")
    check(service, sessions, "jobicy", observation, raw)
    with (
        engine.begin() as connection, Operations.context(MigrationContext.configure(connection)),
        pytest.raises(RuntimeError, match="verification history exists"),
    ):
        M3.downgrade()


def test_empty_verification_migration_can_rollback_without_staging_loss(verified_storage, clock):
    engine, sessions = verified_storage
    stage(sessions, clock, "jobicy")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        M3.downgrade()
        M3.upgrade()
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 1
        assert count(db, RemoteFeedOpening) == 0
        assert count(db, RemoteFeedVerificationCheck) == 0
        assert_no_catalog_writes(db)

