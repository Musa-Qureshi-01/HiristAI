import httpx
import pytest
from src.modules.job_search.discovery.company_classification import (
    assess_india,
    role_category,
)
from src.modules.job_search.providers import ats_snapshots
from src.modules.job_search.providers.ashby import AshbyProvider
from src.modules.job_search.providers.contracts import RawJobPosting
from src.modules.job_search.providers.greenhouse import GreenhouseProvider
from src.modules.job_search.providers.lever import LeverProvider


def posting(**fields):
    return RawJobPosting(**{"external_id": "one", "title": "Software Engineer", "company_name": "Example",
                            "source_url": "https://example.com/jobs/one", **fields})


@pytest.mark.parametrize(("title", "category"), [
    ("Senior Backend Engineer", "technical"), ("Data Scientist", "technical"),
    ("Technical Program Manager", "adjacent"), ("UX Designer", "adjacent"),
    ("Technical Recruiter", "other"), ("Payroll Manager", "other"),
    ("Sales Engineer", "other"), ("Product Manager", "other"),
])
def test_deterministic_title_scope(title, category):
    assert role_category(title) == category


@pytest.mark.parametrize(("fields", "status"), [
    ({"location_raw": "Bengaluru, India"}, "eligible"),
    ({"raw_metadata": {"work_location_country": "IN"}}, "eligible"),
    ({"description_html_or_text": "Applicants based in India are welcome."}, "eligible"),
    ({"description_html_or_text": "Applicants worldwide may apply."}, "eligible"),
    ({"location_raw": "United States only", "remote_hint": "remote"}, "ineligible"),
    ({"description_html_or_text": "Candidates from India are not eligible."}, "ineligible"),
    ({"location_raw": "Remote", "remote_hint": "remote"}, "unknown"),
    ({"description_html_or_text": "This role is not open to applicants worldwide."}, "unknown"),
    ({"location_raw": "London", "description_html_or_text": "Visa sponsorship is available."}, "unknown"),
    ({"location_raw": "India", "description_html_or_text": "United States only."}, "unknown"),
])
def test_india_eligibility_requires_role_evidence(fields, status):
    assert assess_india(posting(**fields))["status"] == status


def test_visa_relocation_and_work_auth_remain_separate():
    result = assess_india(posting(description_html_or_text=(
        "You need existing US work authorization. Visa sponsorship is not available. Relocation assistance is provided."
    )))
    assert result["status"] == "unknown"
    assert result["visa_sponsorship"]["status"] == "no"
    assert result["relocation"]["status"] == "yes"
    assert "work authorization" in result["work_authorization"]


def mock_pages(monkeypatch, pages, *, status=200, headers=None):
    requests = []

    def fetch(url, *, allowed_hosts, **_):
        requests.append(httpx.URL(url))
        payload = next(pages)
        request = httpx.Request("GET", url)
        assert allowed_hosts == {request.url.host}
        if isinstance(payload, int):
            return httpx.Response(payload, request=request)
        return httpx.Response(status, json=payload, headers=headers, request=request)

    monkeypatch.setattr(ats_snapshots, "safe_http_get", fetch)
    return requests


def lever_row(job_id):
    return {"id": job_id, "text": "Platform Engineer", "hostedUrl": f"https://jobs.lever.co/example/{job_id}"}


@pytest.mark.parametrize(("pages", "state", "observed"), [
    (([lever_row("A"), lever_row("B")], [lever_row("C")]), "complete", {"A", "B", "C"}),
    (([lever_row("A"), lever_row("B")], []), "complete", {"A", "B"}),
    (([lever_row("A"), lever_row("B")], 403), "partial", {"A", "B"}),
    (([lever_row("A"), lever_row("B")], [lever_row("A")]), "partial", {"A", "B"}),
    (([lever_row("A"), lever_row("B")], {"unexpected": True}), "partial", {"A", "B"}),
    (([],), "partial", set()),
    ((429,), "failed", set()),
])
def test_lever_validates_pagination(monkeypatch, pages, state, observed):
    monkeypatch.setattr(ats_snapshots, "PAGE_SIZE", 2)
    requests = mock_pages(monkeypatch, iter(pages))
    result = LeverProvider().fetch_company_jobs("example")
    assert result.completeness == state
    assert result.observed_ids == observed
    assert [url.params["skip"] for url in requests] == [str(i * 2) for i in range(len(pages))]


def test_pagination_page_cap_is_partial(monkeypatch):
    monkeypatch.setattr(ats_snapshots, "PAGE_SIZE", 1)
    monkeypatch.setattr(ats_snapshots, "MAX_PAGES", 2)
    mock_pages(monkeypatch, iter([[lever_row("A")], [lever_row("B")]]))
    result = LeverProvider().fetch_company_jobs("example")
    assert result.pages_read == 2
    assert result.completeness == "partial"


def test_greenhouse_total_and_malformed_rows(monkeypatch):
    row = {"id": 42, "title": "Software Engineer", "absolute_url": "https://boards.greenhouse.io/example/jobs/42"}
    for expected, rows, state in [(1, [row], "complete"), (2, [row], "partial"), (1, [{"id": 42}], "partial")]:
        mock_pages(monkeypatch, iter([{"jobs": rows, "meta": {"total": expected}}]))
        result = GreenhouseProvider().fetch_company_jobs("example")
        assert result.completeness == state and result.observed_ids == {"42"}
    mock_pages(monkeypatch, iter([{"jobs": [row], "meta": {"total": 1, "nextPage": "/ignored"}}]))
    assert GreenhouseProvider().fetch_company_jobs("example").completeness == "partial"


@pytest.mark.parametrize("provider", ["greenhouse", "lever"])
def test_metadata_snapshot_discards_description_and_unapproved_fields(monkeypatch, provider):
    posting_id = "d0c6cf8b-06ea-4a4d-a64e-5434548e3aef"
    if provider == "greenhouse":
        adapter = GreenhouseProvider()
        apply = "https://job-boards.greenhouse.io/example/jobs/42"
        payload = {"jobs": [{"id": 42, "title": "Software Engineer", "location": {"name": "Mumbai"},
                             "content": "unapproved description", "absolute_url": apply}], "meta": {"total": 1}}
    else:
        adapter = LeverProvider()
        apply = f"https://jobs.lever.co/example/{posting_id}/apply"
        payload = [{"id": posting_id, "text": "Software Engineer", "categories": {"location": "Remote"},
                    "country": "IN", "descriptionPlain": "unapproved description", "applyUrl": apply}]
    requests = mock_pages(monkeypatch, iter([payload]))
    result = adapter.fetch_company_jobs("example", config={"metadata_only": True})
    job, = result.jobs
    assert result.completeness == "complete"
    assert job.apply_url == apply and not job.description_html_or_text and not job.raw_metadata
    assert job.location_raw == ("Mumbai" if provider == "greenhouse" else "Remote, India")
    assert "content" not in requests[0].params


def test_ashby_board_uses_existing_url_identity_and_structured_location(monkeypatch):
    url = "https://jobs.ashbyhq.com/Example.ai/abc"
    row = {"title": "Software Engineer", "jobUrl": url, "address": {"postalAddress": {"addressCountry": "IND"}}}
    requests = mock_pages(monkeypatch, iter([{"jobs": [row]}]))
    result = AshbyProvider().fetch_company_jobs("Example.ai")
    assert result.completeness == "complete"
    assert requests[0].path == "/posting-api/job-board/Example.ai"
    assert result.observed_ids == {url}
    assert assess_india(result.jobs[0])["status"] == "eligible"


@pytest.mark.parametrize(("status", "headers"), [
    (206, {}), (200, {"Content-Range": "items 0-0/4"}),
    (200, {"Link": "<https://unused.example>; rel=next"}),
])
def test_http_truncation_cannot_establish_absence(monkeypatch, status, headers):
    mock_pages(monkeypatch, iter([[lever_row("A")]]), status=status, headers=headers)
    result = LeverProvider().fetch_company_jobs("example")
    assert result.completeness == "partial"
    assert result.observed_ids == {"A"}
