"""Lever public Postings API adapter."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from ..security import safe_http_get
from .contracts import ProviderFetchResult, RawJobPosting


def _parse_ms(ms: float | None) -> datetime | None:
    if not ms:
        return None
    try:
        return datetime.fromtimestamp(float(ms) / 1000.0, tz=UTC)
    except (ValueError, OSError):
        return None


class LeverProvider:
    """Fetches public postings from api.lever.co/v0/postings/{company}."""

    provider_type = "lever"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(
        self,
        board_token_or_url: str,
        *,
        config: dict[str, Any] | None = None,
    ) -> ProviderFetchResult:
        token = board_token_or_url.strip().rstrip("/").split("/")[-1]
        url = f"https://api.lever.co/v0/postings/{token}?mode=json"
        response = safe_http_get(url, client=self._client)
        response.raise_for_status()
        items = response.json()
        if not isinstance(items, list):
            return ProviderFetchResult(provider_type=self.provider_type, warnings=["Unexpected Lever payload."])

        company_name = (config or {}).get("company_name") or token.replace("-", " ").title()
        jobs = [self.parse_posting(item, company_name) for item in items]
        return ProviderFetchResult(provider_type=self.provider_type, jobs=jobs)

    @staticmethod
    def parse_posting(item: dict, company_name: str) -> RawJobPosting:
        categories = item.get("categories") or {}
        sections = [item.get("descriptionPlain") or item.get("description") or ""]
        for lst in item.get("lists", []):
            sections.append(f"{lst.get('text', '')}\n{lst.get('content', '')}")
        return RawJobPosting(
            external_id=str(item["id"]),
            title=str(item.get("text") or "").strip(),
            company_name=company_name,
            source_url=str(item.get("hostedUrl") or ""),
            apply_url=str(item.get("applyUrl") or item.get("hostedUrl") or ""),
            location_raw=categories.get("location"),
            description_html_or_text="\n\n".join(s for s in sections if s),
            remote_hint=item.get("workplaceType"),
            employment_type_hint=categories.get("commitment"),
            posted_at=_parse_ms(item.get("createdAt")),
            raw_metadata={"team": categories.get("team")},
        )

    def fetch_company_jobs(self, token: str, *, config: dict | None = None) -> ProviderFetchResult:
        from .ats_snapshots import fetch_ats_snapshot

        return fetch_ats_snapshot(self.provider_type, token, self.parse_posting, config, self._client)
