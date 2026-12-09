import asyncio

import httpx
import pytest

from src.modules.job_search import security
from src.modules.job_search.providers import generic_career
from src.modules.job_search.providers.generic_browser import render_document
from src.modules.job_search.providers.generic_career import GenericCareerProvider

BASE = "https://example.com/careers"
XHR = {"kind": "xhr", "items": "jobs", "title": "title", "url": "link", "total": "total", "next_page": "next"}
HTML = {"kind": "html", "rows": ".job", "title": "h2", "url": "a", "total": "#count"}
JSONLD = {"kind": "jsonld", "total": "#count"}
ROW = {"title": "Software Engineer", "link": "/job/1"}
DOCUMENT = '<span id="count">1</span><div class="job"><h2>Software Engineer</h2><a href="/job/1">View</a></div>'


def fetch(*strategies):
    return GenericCareerProvider().fetch_company_jobs(
        BASE, config={"company_name": "Example", "extraction": {"strategies": list(strategies)}},
    )


def mock_pages(monkeypatch, *pages):
    pending = iter(pages)

    def request(url, **kwargs):
        assert kwargs["allowed_hosts"] == {"example.com"}
        assert kwargs["max_bytes"] == 2_000_000
        status, payload = next(pending)
        options = {"text": payload} if isinstance(payload, str) else {"json": payload}
        return httpx.Response(status, request=httpx.Request("GET", url), **options)

    monkeypatch.setattr(generic_career, "safe_http_get", request)


def test_xhr_pagination_proves_total_and_preserves_stable_identity(monkeypatch):
    mock_pages(monkeypatch, (200, {"jobs": [ROW], "total": 2, "next": "?page=2"}),
               (200, {"jobs": [{**ROW, "link": "/job/2"}], "total": 2}))
    result = fetch(XHR)
    assert (result.completeness, result.pages_read, result.expected_count) == ("complete", 2, 2)
    assert len(result.observed_ids) == 2
    mock_pages(monkeypatch, (200, DOCUMENT))
    html = fetch(HTML)
    assert html.completeness == "complete"
    assert html.jobs[0].external_id == result.jobs[0].external_id


def test_jsonld_and_ordered_fallback(monkeypatch):
    body = '<span id="count">1</span><script type="application/ld+json">{"@graph":[{"@type":"JobPosting","title":"Software Engineer","url":"/job/1","jobLocation":{"address":{"addressCountry":"IN"}}}]}</script>'
    mock_pages(monkeypatch, (200, "malformed JSON"), (200, body))
    result = fetch(XHR, JSONLD, HTML)
    assert result.completeness == "complete" and result.strategy == "jsonld"
    assert result.jobs[0].raw_metadata["work_location_country"] == "IN"


@pytest.mark.parametrize("page", [
    (200, {"jobs": [], "total": 0}),
    (200, {"jobs": [ROW], "total": 2, "hasMore": True}),
    (200, {"jobs": [ROW, {}], "total": 2}),
    (206, {"jobs": [ROW], "total": 1}),
])
def test_inconclusive_results_never_qualify_for_absence(monkeypatch, page):
    mock_pages(monkeypatch, page)
    assert fetch(XHR).completeness == "partial"


def test_interruption_and_changed_selector(monkeypatch):
    mock_pages(monkeypatch, (200, {"jobs": [ROW], "total": 2, "next": "?page=2"}), (503, {}))
    partial = fetch(XHR)
    assert partial.completeness == "partial" and len(partial.jobs) == 1
    mock_pages(monkeypatch, (200, DOCUMENT))
    assert fetch({**HTML, "rows": ".changed"}).completeness == "partial"
    assert fetch({**HTML, "rows": "#"}).quarantine_reason == "invalid_generic_configuration"


def test_access_denied_never_falls_through(monkeypatch):
    mock_pages(monkeypatch, (403, {}))
    assert fetch(XHR, HTML).quarantine_reason == "generic_destination_or_access_denied"
    mock_pages(monkeypatch, (200, '<form><input type="password"></form>'))
    assert fetch(HTML).quarantine_reason == "generic_destination_or_access_denied"
    mock_pages(monkeypatch, (200, '<form id="challenge-form"></form>'))
    assert fetch(XHR, HTML).quarantine_reason == "generic_destination_or_access_denied"


def test_unsafe_redirect_never_connects(monkeypatch):
    original = httpx.AsyncClient
    connections = []

    def handler(request):
        connections.append(request.headers["Host"])
        return httpx.Response(302, headers={"Location": "https://elsewhere.example/careers"})

    monkeypatch.setattr(security, "_resolve_host_ips", lambda *_: ("93.184.216.34",))
    monkeypatch.setattr(security.httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    assert fetch(XHR, HTML).quarantine_reason == "generic_destination_or_access_denied"
    assert connections == ["example.com"]


def test_rate_budget_is_shared_across_pages(monkeypatch):
    now = [0]
    starts = []

    async def fake_sleep(delay):
        now[0] += delay

    def request(url, *, before_request, **_):
        asyncio.run(before_request())
        starts.append(now[0])
        payload = {"jobs": [ROW], "total": 2, "next": "?page=2"} if len(starts) == 1 else {
            "jobs": [{**ROW, "link": "/job/2"}], "total": 2,
        }
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr(generic_career, "monotonic", lambda: now[0])
    monkeypatch.setattr(generic_career.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(generic_career, "safe_http_get", request)
    assert fetch(XHR).completeness == "complete"
    assert starts == [0, 2]


def test_browser_flag_is_independent_and_defaults_off(monkeypatch):
    monkeypatch.delenv("JOB_SEARCH_COMPANY_BROWSER_ENABLED", raising=False)
    result = fetch({**HTML, "kind": "browser"})
    assert result.completeness == "failed"
    with pytest.raises(RuntimeError, match="disabled"):
        render_document(DOCUMENT, 5)


def test_browser_runtime_disables_scripts_and_network(monkeypatch):
    from pathlib import Path

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).is_file():
            pytest.skip("Playwright Chromium executable is not installed in this environment.")
    monkeypatch.setenv("JOB_SEARCH_COMPANY_BROWSER_ENABLED", "true")
    document = DOCUMENT + '<script>document.querySelector("h2").textContent = "changed"</script><iframe src="https://external.invalid"></iframe>'
    rendered = render_document(document, 10)
    assert "<h2>Software Engineer</h2>" in rendered
