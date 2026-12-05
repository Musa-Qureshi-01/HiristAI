"""Isolated JobSpy (speedyapply/JobSpy) adapter with bounded results."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..contracts import ProviderFetchResult, RawJobPosting


class JobSpyProvider:
    """Adapter around python-jobspy for multi-board discovery."""

    provider_type = "jobspy"

    def fetch_jobs(
        self,
        board_token_or_url: str,
        *,
        config: dict[str, Any] | None = None,
    ) -> ProviderFetchResult:
        try:
            from jobspy import scrape_jobs
        except (ImportError, OSError) as exc:
            raise RuntimeError(
                f"JobSpy runtime is unavailable in this environment: {exc}"
            ) from exc

        cfg = config or {}
        sites = cfg.get("sites") or ["indeed", "linkedin"]
        location = cfg.get("location") or "India"
        results_wanted = min(int(cfg.get("results_wanted", 20)), 50)
        hours_old = int(cfg.get("hours_old", 72))

        df = scrape_jobs(
            site_name=sites,
            search_term=board_token_or_url,
            location=location,
            results_wanted=results_wanted,
            hours_old=hours_old,
            country_indeed=cfg.get("country_indeed", "India"),
        )
        if df is None or df.empty:
            return ProviderFetchResult(provider_type=self.provider_type, jobs=[])

        jobs: list[RawJobPosting] = []
        for row in df.to_dict(orient="records"):
            url = str(row.get("job_url") or row.get("job_url_direct") or "").strip()
            if not url:
                continue
            posted = row.get("date_posted")
            posted_dt = None
            if hasattr(posted, "year"):
                posted_dt = datetime(posted.year, posted.month, posted.day, tzinfo=UTC)
            jobs.append(
                RawJobPosting(
                    external_id=str(row.get("id") or url),
                    title=str(row.get("title") or "").strip(),
                    company_name=str(row.get("company") or "Unknown").strip(),
                    source_url=url,
                    apply_url=str(row.get("job_url_direct") or url),
                    location_raw=str(row.get("location") or "") or None,
                    description_html_or_text=str(row.get("description") or ""),
                    remote_hint="remote" if row.get("is_remote") else None,
                    employment_type_hint=str(row.get("job_type") or "") or None,
                    salary_min=int(row["min_amount"]) if row.get("min_amount") else None,
                    salary_max=int(row["max_amount"]) if row.get("max_amount") else None,
                    salary_currency=str(row.get("currency") or "") or None,
                    posted_at=posted_dt,
                    raw_metadata={"site": row.get("site")},
                )
            )
        return ProviderFetchResult(provider_type=self.provider_type, jobs=jobs)
