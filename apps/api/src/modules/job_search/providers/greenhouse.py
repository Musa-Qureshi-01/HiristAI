"""Greenhouse public Job Board API adapter."""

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


class GreenhouseProvider:
    """Fetches public postings from boards-api.greenhouse.io."""

    provider_type = "greenhouse"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(
        self,
        board_token_or_url: str,
        *,
        config: dict[str, Any] | None = None,
    ) -> ProviderFetchResult:
        token = board_token_or_url.strip().rstrip("/").split("/")[-1]
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        response = safe_http_get(url, client=self._client)
        response.raise_for_status()
        payload = response.json()

        company_name = (config or {}).get("company_name") or token.replace("-", " ").title()
        jobs = [self.parse_posting(item, company_name) for item in payload.get("jobs", [])]
        return ProviderFetchResult(provider_type=self.provider_type, jobs=jobs)

    @staticmethod
    def parse_posting(item: dict, company_name: str) -> RawJobPosting:
        location = (item.get("location") or {}).get("name")
        return RawJobPosting(
            external_id=str(item["id"]),
            title=str(item.get("title") or "").strip(),
            company_name=company_name,
            source_url=str(item.get("absolute_url") or ""),
            apply_url=str(item.get("absolute_url") or ""),
            location_raw=location,
            description_html_or_text=str(item.get("content") or ""),
            posted_at=_parse_iso(item.get("updated_at")),
            raw_metadata={"departments": [d.get("name") for d in item.get("departments", [])]},
        )

    def fetch_company_jobs(self, token: str, *, config: dict | None = None) -> ProviderFetchResult:
        from .ats_snapshots import fetch_ats_snapshot

        return fetch_ats_snapshot(self.provider_type, token, self.parse_posting, config, self._client)
