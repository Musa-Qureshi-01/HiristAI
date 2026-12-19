"""Regression tests for the live JobSpy adapter boundary."""

from types import SimpleNamespace

import pandas as pd
from src.modules.job_search.providers.jobspy_provider import JobSpyProvider


def test_live_adapter_handles_nan_salary_and_forwards_proxy(monkeypatch) -> None:
    calls = {}

    def scrape_jobs(**kwargs):
        calls.update(kwargs)
        frame = pd.DataFrame([{
            "site": "naukri",
            "id": "job-1",
            "title": "Software Engineer",
            "company": "Example",
            "job_url": "https://www.naukri.com/job-listings-job-1",
            "job_url_direct": None,
            "location": "India",
            "description": "Build software",
            "is_remote": False,
            "job_type": None,
            "min_amount": float("nan"),
            "max_amount": float("nan"),
            "currency": None,
            "date_posted": pd.NaT,
        }])
        frame.attrs = {"errors": {}, "warnings": {}}
        return frame

    monkeypatch.setitem(__import__("sys").modules, "jobspy", SimpleNamespace(scrape_jobs=scrape_jobs))
    result = JobSpyProvider().fetch_jobs(
        "software engineer",
        config={"sites": ["naukri"], "proxy": "http://proxy.example:8080"},
    )

    assert calls["proxies"] == "http://proxy.example:8080"
    assert result.board_outcome == "success"
    assert result.diagnostics == {"errors": {}, "warnings": {}, "raw_count": 1,
                                  "normalized_count": 1, "skipped_rows": 0}
    assert result.jobs[0].salary_min is None
    assert result.jobs[0].salary_max is None
    assert result.jobs[0].posted_at is None


def test_live_adapter_reports_blocked_empty_board(monkeypatch) -> None:
    def scrape_jobs(**_kwargs):
        frame = pd.DataFrame()
        frame.attrs = {"errors": {"linkedin": "response status code 429 (blocked: use a proxy)"}, "warnings": {}}
        return frame

    monkeypatch.setitem(__import__("sys").modules, "jobspy", SimpleNamespace(scrape_jobs=scrape_jobs))
    result = JobSpyProvider().fetch_jobs("software engineer", config={"sites": ["linkedin"]})

    assert result.jobs == []
    assert result.board_outcome == "blocked"
    assert "provider_error:linkedin" in result.warnings
    assert result.diagnostics["errors"]["linkedin"].startswith("response status code 429")
