"""Read a bounded page from an approved India job feed."""

from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..security import safe_http_get
from ..verification.jobspy_evidence import BOARD_HOSTS, _board_listing, fixture_url
from .contracts import ProviderFetchResult, RawJobPosting
from .jobspy_provider import PILOT_RESULT_LIMIT


class FeedPosting(RawJobPosting):
    country: str | None = None
    india_eligible: bool = Field(default=False, strict=True)


class FeedPage(BaseModel):
    jobs: list[dict] = Field(max_length=PILOT_RESULT_LIMIT)
    next_cursor: str | None = Field(max_length=512, min_length=1)


def fetch_feed_page(board: str, endpoint: str, cursor: str | None, *, fetch=None):
    result = ProviderFetchResult(provider_type="jobspy", strategy=f"jobspy:{board}")
    result.board_outcome = "failed"
    result.completeness = "failed"
    try:
        parts = urlsplit(fixture_url(endpoint))
        if parts.query or urlsplit(endpoint).fragment:
            raise ValueError("Expected a query-free feed URL.")
        params = {"country": "IN", "limit": PILOT_RESULT_LIMIT}
        if cursor is not None:
            params["cursor"] = cursor
        url = urlunsplit(parts._replace(query=urlencode(params)))
        response = (fetch or safe_http_get)(url, allowed_hosts=frozenset({parts.hostname}),
                                            timeout=10, max_bytes=1_000_000)
        if response.status_code in {401, 403, 429}:
            result.board_outcome = "blocked"
            result.warnings.append("provider_blocked")
            return result, None
        if response.status_code != 200:
            result.warnings.append("provider_error")
            return result, None
        page = FeedPage.model_validate_json(response.content)
    except (httpx.HTTPError, ValueError, TimeoutError):
        result.warnings.append("provider_error")
        return result, None

    jobs = {}
    for data in page.jobs:
        try:
            job = FeedPosting.model_validate(data)
            source_url = fixture_url(job.source_url)
            if urlsplit(source_url).hostname not in BOARD_HOSTS[board] or not _board_listing(board, source_url):
                raise ValueError("Invalid listing URL.")
            if not (0 < len(job.external_id.strip()) <= 255 and job.title.strip() and job.company_name.strip()):
                raise ValueError("Missing listing identity.")
        except (ValidationError, ValueError):
            if "invalid_row" not in result.warnings:
                result.warnings.append("invalid_row")
            continue
        if (job.country or "").strip().lower() not in {"india", "in", "ind"} and not job.india_eligible:
            continue
        jobs[job.external_id] = RawJobPosting(
            external_id=job.external_id, source_url=source_url, title=job.title[:512],
            company_name=job.company_name[:255], location_raw=(job.location_raw or "")[:255] or None,
            description_html_or_text=job.description_html_or_text[:64_000],
            remote_hint=job.remote_hint if job.remote_hint in {"remote", "hybrid", "onsite"} else None,
            posted_at=job.posted_at, raw_metadata={"site": board},
        )
    result.jobs = list(jobs.values())
    result.completeness = "partial"
    result.board_outcome = "partial" if result.warnings else ("success" if jobs else "empty")
    result.diagnostics = {"raw_count": len(page.jobs)}
    return result, page.next_cursor
