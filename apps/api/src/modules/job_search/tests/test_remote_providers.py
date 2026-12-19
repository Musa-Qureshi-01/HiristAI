"""Offline fixtures for the disabled remote-feed provider milestone."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4
from xml.sax.saxutils import escape

import httpx
import pytest

from src.modules.job_search import security
from src.modules.job_search.discovery.ingestion import (
    persist_discovery_postings,
    run_source_discovery,
)
from src.modules.job_search.providers import remote_feeds
from src.modules.job_search.providers.contracts import ProviderFetchResult
from src.modules.job_search.providers.registry import (
    REMOTE_FEED_TYPES,
    get_company_provider,
    get_provider,
    get_remote_feed_provider,
)

HIMALAYAS = {
    "guid": "h-001",
    "title": "Software Engineer",
    "companyName": "Example Company",
    "companySlug": "example",
    "applicationLink": "https://himalayas.app/companies/example/jobs/software-engineer?utm_source=api&ref=abc",
    "description": "<p>Build software</p><script>bad()</script>",
    "locationRestrictions": ["India", "Philippines"],
    "timezoneRestrictions": [5.5, 8],
    "employmentType": "Full Time",
    "seniority": ["Mid-level"],
    "categories": ["Engineering"],
    "minSalary": 1000000,
    "maxSalary": 1500000,
    "currency": "INR",
    "salaryPeriod": "annual",
    "pubDate": 1797614369,
    "expiryDate": 1799000000,
}
JOBICY = {
    "id": 123456,
    "jobSlug": "123456-example-role",
    "jobTitle": "Platform Engineer",
    "companyName": "Example Company",
    "companySlug": "example",
    "url": "https://jobicy.com/jobs/123456-example-role?ref=api",
    "jobGeo": "APAC",
    "jobType": ["Full-Time", "Contract"],
    "jobTypeSlugs": ["full-time", "contract"],
    "jobIndustry": ["Engineering"],
    "jobLevel": "Senior",
    "jobLevelSlugs": ["senior"],
    "jobDescription": "<p>Design systems</p>",
    "pubDate": "2026-12-18T12:00:00+00:00",
    "expiryDate": "2027-01-01T00:00:00Z",
    "salaryMin": 25.5,
    "salaryMax": 45,
    "salaryCurrency": "USD",
    "salaryPeriod": "hourly",
}
REMOTEOK = {
    "id": "1139002",
    "position": "Software Engineer",
    "company": "Example Company",
    "url": "https://remoteOK.com/remote-jobs/remote-software-engineer-1139002?ref=source",
    "apply_url": "https://remoteok.com/l/1139002?utm_source=api",
    "location": "Asia",
    "description": "<p>Backend development</p>",
    "tags": ["python", "engineering"],
    "salary_min": 80000,
    "salary_max": 100000,
    "date": "2026-12-18T10:00:00+00:00",
    "verified": True,
}
REMOTEOK_NOTICE = {"legal": "Credit Remote OK and link to the original listing."}
WWR_LINK = "https://weworkremotely.com/remote-jobs/example-software-engineer?utm_source=rss&utm_medium=feed"
WWR_GUID = "https://weworkremotely.com/remote-jobs/example-software-engineer"


def rss(*items):
    return "<rss version='2.0'><channel><title>Remote jobs</title>" + "".join(items) + "</channel></rss>"


def rss_item(title="Example Company: Software Engineer", guid=WWR_GUID, region="Anywhere in the World"):
    return (
        "<item><title>" + escape(title) + "</title><guid>" + escape(guid)
        + "</guid><link>" + escape(WWR_LINK) + "</link>"
        + "<description><![CDATA[<p>Build secure software.</p>]]></description>"
        + "<pubDate>Fri, 18 Dec 2026 10:00:00 GMT</pubDate>"
        + "<region>" + escape(region) + "</region><country>US</country>"
        + "<state>California</state><category>Programming</category>"
        + "<category>Full Stack</category><type>Full-Time</type></item>"
    )


def himalayas_page(*items, cursor=None, total=1):
    return {"jobs": list(items), "nextCursor": cursor, "totalCount": total}


def jobicy_page(*items, cursor=None):
    return {"success": True, "jobs": list(items), "nextCursor": cursor, "hasMore": cursor is not None}


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch):
    monkeypatch.setattr(security, "_resolve_host_ips", lambda _host, _port: ("93.184.216.34",))


@pytest.fixture
def fetch_fixture():
    def create(provider_type, handler):
        requests = []

        def transport(request):
            requests.append(request)
            assert request.url.host == "93.184.216.34"
            return handler(request)

        adapter = get_remote_feed_provider(provider_type, fixture_transport=httpx.MockTransport(transport))
        return adapter, requests

    return create


def run_fixture(fetch_fixture, name, payload, *, config=None):
    kwargs = (
        {"content": payload.encode(), "headers": {"Content-Type": "application/rss+xml"}}
        if isinstance(payload, str) else {"json": payload}
    )
    adapter, requests = fetch_fixture(name, lambda _: httpx.Response(200, **kwargs))
    return adapter.fetch_jobs(adapter.endpoint, config=config), requests


@pytest.mark.parametrize("name", sorted(REMOTE_FEED_TYPES))
def test_providers_disabled_and_excluded_from_live_registries(name, monkeypatch):
    monkeypatch.setattr(remote_feeds, "safe_http_get_fixture", lambda *_a, **_kw: pytest.fail("Transport called"))
    adapter = get_remote_feed_provider(name)
    result = adapter.fetch_jobs(adapter.endpoint, config={"enabled": True})
    assert result.jobs == []
    assert result.warnings == ["remote_feed_disabled"]
    assert result.completeness == "failed"
    with pytest.raises(ValueError, match="disabled"):
        get_provider(name)
    with pytest.raises(ValueError, match="disabled"):
        get_company_provider(name)


@pytest.mark.parametrize("name", sorted(REMOTE_FEED_TYPES))
def test_generic_ingestion_cannot_collect_or_persist_remote_feeds(name):
    db = Mock()
    source = SimpleNamespace(id=uuid4(), provider_type=name)
    provider = Mock()
    run = run_source_discovery(db, source, provider=provider)
    assert run.status == "failed"
    assert "disabled" in run.error_message
    provider.fetch_jobs.assert_not_called()
    db.scalars.assert_not_called()
    with pytest.raises(ValueError, match="publication is disabled"):
        persist_discovery_postings(
            db, source, run, ProviderFetchResult(provider_type=name), now=datetime.now(UTC),
        )
    db.scalars.assert_not_called()


def test_remote_result_cannot_be_persisted_under_existing_source():
    db = Mock()
    with pytest.raises(ValueError, match="publication is disabled"):
        persist_discovery_postings(
            db, SimpleNamespace(provider_type="greenhouse"), Mock(),
            ProviderFetchResult(provider_type="himalayas"), now=datetime.now(UTC),
        )
    db.scalars.assert_not_called()


def test_live_http_transport_cannot_enable_adapter():
    with httpx.HTTPTransport() as transport, pytest.raises(TypeError, match="offline fixture"):
        get_remote_feed_provider("jobicy", fixture_transport=transport)


def test_himalayas_fixture_preserves_url_and_india_evidence(fetch_fixture):
    result, requests = run_fixture(fetch_fixture, "himalayas", himalayas_page(HIMALAYAS))
    assert requests[0].headers["Host"] == "himalayas.app"
    assert requests[0].url.params["limit"] == "20"
    job = result.jobs[0]
    assert job.source_url == job.apply_url == HIMALAYAS["applicationLink"]
    assert job.external_id == "h-001"
    assert job.location_raw == "India, Philippines"
    assert job.raw_metadata["timezone_restrictions"] == [5.5, 8]
    assert job.raw_metadata["country_restrictions"] == ["India", "Philippines"]
    assert job.salary_min == 1000000 and job.salary_currency == "INR"
    assert job.raw_metadata["salary_period"] == "annual"
    assert job.raw_metadata["expires_at"] == datetime.fromtimestamp(1799000000, UTC).isoformat()
    assert job.description_html_or_text == "Build software"
    assert job.raw_metadata["application_verification"] == "unverified"
    assert result.board_outcome == "success"
    assert result.completeness == "partial"  # A feed traversal cannot close listings.


def test_himalayas_distinguishes_missing_and_empty_geography(fetch_fixture):
    worldwide = dict(HIMALAYAS, locationRestrictions=[], timezoneRestrictions=[])
    missing = dict(HIMALAYAS, guid="h-002", locationRestrictions=None, timezoneRestrictions=None)
    result, _ = run_fixture(fetch_fixture, "himalayas", himalayas_page(worldwide, missing))
    assert result.jobs[0].raw_metadata["country_restrictions"] == []
    assert result.jobs[0].raw_metadata["timezone_restrictions"] == []
    assert result.jobs[1].raw_metadata["country_restrictions"] is None
    assert result.jobs[1].raw_metadata["timezone_restrictions"] is None


def test_jobicy_public_link_and_fractional_salary(fetch_fixture):
    result, requests = run_fixture(fetch_fixture, "jobicy", jobicy_page(JOBICY))
    assert requests[0].url.params["count"] == "100"
    job = result.jobs[0]
    assert job.source_url == JOBICY["url"]
    assert job.apply_url is None
    assert job.location_raw == "APAC"
    assert job.raw_metadata["employment_types"] == ["Full-Time", "Contract"]
    assert job.raw_metadata["employment_type_slugs"] == ["full-time", "contract"]
    assert job.raw_metadata["salary_period"] == "hourly"
    assert job.raw_metadata["salary_min_raw"] == 25.5
    assert job.salary_min is None and job.salary_max == 45
    assert job.raw_metadata["expires_at"] == "2027-01-01T00:00:00+00:00"


def test_jobicy_documented_legacy_and_slug_only_url(fetch_fixture):
    item = {k: v for k, v in JOBICY.items() if k not in {"salaryMin", "salaryMax", "salaryPeriod"}}
    item.update(url="https://jobicy.com/jobs/example-role", annualSalaryMin=100, annualSalaryMax=200)
    result, _ = run_fixture(fetch_fixture, "jobicy", jobicy_page(item))
    assert result.jobs[0].salary_min == 100
    assert result.jobs[0].raw_metadata["salary_period"] == "annual"


def test_remoteok_legal_header_and_unverified_apply_path(fetch_fixture):
    result, _ = run_fixture(fetch_fixture, "remoteok", [REMOTEOK_NOTICE, REMOTEOK])
    job = result.jobs[0]
    assert result.diagnostics["feed_terms_notice"] == REMOTEOK_NOTICE["legal"]
    assert job.source_url == REMOTEOK["url"]
    assert job.apply_url == REMOTEOK["apply_url"]
    assert job.raw_metadata["provider_verified"] is True
    assert job.raw_metadata["application_verification"] == "unverified"
    assert job.raw_metadata["geography"] == "Asia"
    assert job.salary_min == 80000
    assert job.salary_currency is None  # Currency is not supplied in this fixture.
    assert result.completeness == "partial"


def test_wwr_rss_preserves_attribution_and_separates_office_geography(fetch_fixture):
    result, _ = run_fixture(fetch_fixture, "weworkremotely", rss(rss_item(), rss_item()))
    assert len(result.jobs) == 1
    job = result.jobs[0]
    assert job.title == "Software Engineer"
    assert job.company_name == "Example Company"
    assert job.source_url == WWR_LINK
    assert job.apply_url is None
    assert job.external_id == WWR_GUID
    assert job.location_raw == "Anywhere in the World"
    assert job.raw_metadata["company_country"] == "US"
    assert job.raw_metadata["categories"] == ["Programming", "Full Stack"]
    assert result.diagnostics["duplicate_count"] == 1
    assert result.diagnostics["traversal_complete"] is True
    assert result.completeness == "partial"


def test_wwr_conflicting_duplicate_is_inconclusive(fetch_fixture):
    result, _ = run_fixture(fetch_fixture, "weworkremotely", rss(rss_item(), rss_item(region="US only")))
    assert len(result.jobs) == 1
    assert result.warnings == ["duplicate_listing"]
    assert result.diagnostics["traversal_complete"] is False


def test_unexpected_content_type_is_inconclusive(fetch_fixture):
    adapter, _ = fetch_fixture("jobicy", lambda _: httpx.Response(200, text="Access denied"))
    result = adapter.fetch_jobs(adapter.endpoint)
    assert not result.jobs
    assert result.board_outcome == "malformed"


@pytest.mark.parametrize("provider,first,second,page", [
    ("himalayas", HIMALAYAS, dict(HIMALAYAS, guid="h-002"), himalayas_page),
    ("jobicy", JOBICY, dict(JOBICY, id=123457, url="https://jobicy.com/jobs/123457-next"), jobicy_page),
])
def test_cursor_pages_preserve_cursor_encoding_and_valid_terminal_state(fetch_fixture, provider, first, second, page):
    cursor = "cursor+/=opaque"

    def handler(request):
        if request.url.params.get("cursor") is None:
            return httpx.Response(200, json=page(first, cursor=cursor))
        assert request.url.params["cursor"] == cursor
        return httpx.Response(200, json=page(second))

    adapter, requests = fetch_fixture(provider, handler)
    result = adapter.fetch_jobs(adapter.endpoint, config={"max_pages": 2})
    assert len(requests) == 2
    assert len(result.jobs) == 2
    assert result.diagnostics["next_cursor"] is None
    assert result.diagnostics["traversal_complete"] is True
    assert result.completeness == "partial"


@pytest.mark.parametrize("provider,item,page", [
    ("himalayas", HIMALAYAS, himalayas_page),
    ("jobicy", JOBICY, jobicy_page),
])
def test_page_cap_preserves_continuation_without_authoritative_claim(fetch_fixture, provider, item, page):
    result, requests = run_fixture(fetch_fixture, provider, page(item, cursor="next"))
    assert len(requests) == 1
    assert result.diagnostics["next_cursor"] == "next"
    assert result.diagnostics["traversal_complete"] is False
    assert result.warnings == ["page_limit_reached"]


def test_cursor_repeat_and_duplicate_page_remain_partial(fetch_fixture):
    payload = himalayas_page(HIMALAYAS, cursor="repeat")
    result, requests = run_fixture(fetch_fixture, "himalayas", payload, config={"max_pages": 3})
    assert len(requests) == 2
    assert len(result.jobs) == 1
    assert result.warnings == ["repeated_cursor"]
    assert result.diagnostics["next_cursor"] == "repeat"
    assert not result.diagnostics["traversal_complete"]


def test_duplicate_identity_across_pages_does_not_advance_checkpoint(fetch_fixture):
    def handler(request):
        cursor = request.url.params.get("cursor")
        return httpx.Response(200, json=himalayas_page(HIMALAYAS, cursor="one" if cursor is None else "two"))

    adapter, _ = fetch_fixture("himalayas", handler)
    result = adapter.fetch_jobs(adapter.endpoint, config={"max_pages": 2})
    assert result.warnings == ["duplicate_listing"]
    assert result.diagnostics["next_cursor"] == "one"


@pytest.mark.parametrize("provider,payload", [
    ("himalayas", {"jobs": [HIMALAYAS]}),
    ("jobicy", {"jobs": [JOBICY], "hasMore": True, "nextCursor": None}),
    ("jobicy", {"success": False, "jobs": [], "hasMore": False, "nextCursor": None}),
    ("remoteok", [REMOTEOK]),
    ("weworkremotely", "<html>Access denied</html>"),
    ("weworkremotely", "<!DOCTYPE rss [<!ENTITY x SYSTEM 'file:///etc/passwd'>]><rss><channel><title>&x;</title></channel></rss>"),
])
def test_malformed_envelope_is_inconclusive(fetch_fixture, provider, payload):
    result, _ = run_fixture(fetch_fixture, provider, payload)
    assert result.jobs == []
    assert result.pages_read == 0
    assert result.completeness == "failed"
    assert result.board_outcome == "malformed"


@pytest.mark.parametrize("provider,payload", [
    ("himalayas", himalayas_page(dict(HIMALAYAS, title=None))),
    ("himalayas", himalayas_page(dict(HIMALAYAS, applicationLink="https://evil.example/companies/x/jobs/y"))),
    ("himalayas", himalayas_page(dict(HIMALAYAS, timezoneRestrictions=["unknown"]))),
    ("jobicy", jobicy_page(dict(JOBICY, url="https://jobicy.com/jobs/999999-wrong"))),
    ("jobicy", jobicy_page(dict(JOBICY, salaryMin=50, salaryMax=10))),
    ("remoteok", [REMOTEOK_NOTICE, dict(REMOTEOK, apply_url="https://127.0.0.1/private")]),
    ("remoteok", [REMOTEOK_NOTICE, dict(REMOTEOK, url="https://remoteok.com/remote-jobs/")]),
    ("weworkremotely", rss(rss_item(title="No company"))),
])
def test_invalid_rows_never_become_verified_or_advance_checkpoint(fetch_fixture, provider, payload):
    result, _ = run_fixture(fetch_fixture, provider, payload)
    assert result.jobs == []
    assert result.warnings == ["invalid_row"]
    assert result.completeness == "partial"
    assert not result.diagnostics["traversal_complete"]


@pytest.mark.parametrize("status", [401, 403, 429])
def test_access_failure_returns_cooldown_evidence_and_stops_fetching(fetch_fixture, status):
    adapter, requests = fetch_fixture("jobicy", lambda _: httpx.Response(status, headers={"Retry-After": "3600"}))
    result = adapter.fetch_jobs(adapter.endpoint, config={"max_pages": 5})
    assert len(requests) == 1
    assert result.jobs == []
    assert result.board_outcome == "blocked"
    assert result.diagnostics["retry_after"] == "3600"
    assert result.completeness == "failed"


def test_partial_traversal_after_rate_limit_preserves_resume_cursor(fetch_fixture):
    def handler(request):
        if request.url.params.get("cursor"):
            return httpx.Response(429, headers={"Retry-After": "60"})
        return httpx.Response(200, json=jobicy_page(JOBICY, cursor="resume"))

    adapter, requests = fetch_fixture("jobicy", handler)
    result = adapter.fetch_jobs(adapter.endpoint, config={"max_pages": 5})
    assert len(requests) == 2
    assert len(result.jobs) == 1
    assert result.board_outcome == "blocked"
    assert result.completeness == "partial"
    assert result.diagnostics["next_cursor"] == "resume"


@pytest.mark.parametrize("target", ["https://evil.example/api", "http://himalayas.app/jobs/api", "https://himalayas.app/other"])
def test_redirect_cannot_change_authorized_destination(fetch_fixture, target):
    def handler(request):
        if request.url.path == "/jobs/api":
            return httpx.Response(302, headers={"Location": target})
        return httpx.Response(200, json=himalayas_page(HIMALAYAS))

    adapter, requests = fetch_fixture("himalayas", handler)
    result = adapter.fetch_jobs(adapter.endpoint)
    assert result.jobs == []
    assert result.completeness == "failed"
    assert len(requests) == (2 if target.endswith("/other") else 1)


def test_response_size_limit_and_unapproved_endpoint(fetch_fixture, monkeypatch):
    monkeypatch.setattr(remote_feeds, "MAX_BYTES", 100)
    adapter, requests = fetch_fixture("jobicy", lambda _: httpx.Response(200, content=b"x" * 101))
    result = adapter.fetch_jobs("https://evil.example/api/jobs")
    assert result.warnings == ["invalid_feed_endpoint"]
    assert not requests
    result = adapter.fetch_jobs(adapter.endpoint)
    assert len(requests) == 1
    assert result.jobs == []
    assert result.completeness == "failed"


@pytest.mark.parametrize("config", [
    {"max_pages": True}, {"max_pages": 6}, {"cursor": "a", "recent_cursors": ["a"]},
    {"cursor": "a\n"}, {"enabled": True}, [], {"recent_cursors": [None]},
])
def test_invalid_config_cannot_trigger_requests(fetch_fixture, config):
    adapter, requests = fetch_fixture("himalayas", lambda _: pytest.fail("Validated before transport"))
    result = adapter.fetch_jobs(adapter.endpoint, config=config)
    assert result.warnings == ["invalid_feed_configuration"]
    assert not requests


def test_terminal_empty_feed_is_not_authoritative_closure(fetch_fixture):
    result, _ = run_fixture(fetch_fixture, "himalayas", himalayas_page(total=0))
    assert result.board_outcome == "empty"
    assert result.jobs == []
    assert result.completeness == "partial"

