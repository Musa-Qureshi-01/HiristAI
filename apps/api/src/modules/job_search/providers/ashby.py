"""Ashby public Job Postings API adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from ..security import safe_http_get
from .contracts import ProviderFetchResult, RawJobPosting


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class AshbyProvider:
    """Fetches public postings from api.ashbyhq.com/posting-api/job-board/{board}."""

    provider_type = "ashby"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(
        self,
        board_token_or_url: str,
        *,
        config: dict[str, Any] | None = None,
    ) -> ProviderFetchResult:
        token = board_token_or_url.strip().rstrip("/").split("/")[-1]
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true"
        response = safe_http_get(url, client=self._client)
        response.raise_for_status()
        payload = response.json()

        company_name = (config or {}).get("company_name") or token.replace("-", " ").title()
        jobs = [self.parse_posting(item, company_name) for item in payload.get("jobs", [])]
        return ProviderFetchResult(provider_type=self.provider_type, jobs=jobs)

    @staticmethod
    def parse_posting(item: dict, company_name: str) -> RawJobPosting:
        is_remote = item.get("isRemote")
        remote_hint = "remote" if is_remote is True else ("onsite" if is_remote is False else None)
        return RawJobPosting(
            external_id=str(item.get("id") or item.get("jobUrl")),
            title=str(item.get("title") or "").strip(),
            company_name=company_name,
            source_url=str(item.get("jobUrl") or ""),
            apply_url=str(item.get("applyUrl") or item.get("jobUrl") or ""),
            location_raw=item.get("location"),
            description_html_or_text=str(
                item.get("descriptionHtml") or item.get("descriptionPlain") or ""
            ),
            remote_hint=remote_hint,
            employment_type_hint=item.get("employmentType"),
            posted_at=_parse_iso(item.get("publishedAt")),
            raw_metadata={"department": item.get("department")},
        )

    def fetch_company_jobs(self, token: str, *, config: dict | None = None) -> ProviderFetchResult:
        from .ats_snapshots import fetch_ats_snapshot

        return fetch_ats_snapshot(self.provider_type, token, self.parse_posting, config, self._client)
