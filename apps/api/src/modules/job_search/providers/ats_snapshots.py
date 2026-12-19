"""Bounded company ATS snapshots using the existing provider row parsers."""

import re
from time import monotonic
from urllib.parse import urlsplit

import httpx

from ..security import safe_http_get
from .contracts import ProviderFetchResult, RawJobPosting

PAGE_SIZE = 100
MAX_PAGES = 10
ENDPOINTS = {
    "greenhouse": ("boards-api.greenhouse.io", "/v1/boards/{}/jobs?content=true"),
    "lever": ("api.lever.co", "/v0/postings/{}?mode=json"),
    "ashby": ("api.ashbyhq.com", "/posting-api/job-board/{}?includeCompensation=true"),
}
_BOARD_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
_ASHBY_BOARD_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9][A-Za-z0-9_-]*)*")
_LEVER_POSTING_ID = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")
APPLY_HOSTS = {
    "greenhouse": frozenset({"job-boards.greenhouse.io", "boards.greenhouse.io"}),
    "lever": frozenset({"jobs.lever.co"}),
}


def valid_board_token(provider: str, token: str) -> bool:
    if provider == "ashby":
        return len(token) <= 100 and bool(_ASHBY_BOARD_TOKEN.fullmatch(token))
    return bool(_BOARD_TOKEN.fullmatch(token))


def official_apply_url(provider: str, token: str, external_id: str) -> str | None:
    if not valid_board_token(provider, token):
        return None
    if provider == "greenhouse" and re.fullmatch(r"[0-9]{1,32}", external_id):
        return f"https://job-boards.greenhouse.io/{token}/jobs/{external_id}"
    if provider == "lever" and _LEVER_POSTING_ID.fullmatch(external_id):
        return f"https://jobs.lever.co/{token}/{external_id}/apply"
    return None


def apply_url_matches(expected: str, target: str, hosts: frozenset[str]) -> bool:
    try:
        parsed = urlsplit(target)
        return (
            parsed.scheme == "https" and parsed.hostname in hosts
            and parsed.port in (None, 443) and parsed.username is None
            and parsed.path.rstrip("/") == urlsplit(expected).path
        )
    except ValueError:
        return False


def _metadata_posting(provider, token, external_id, item, name):
    apply_url = official_apply_url(provider, token, external_id)
    if not apply_url:
        raise ValueError("Invalid posting identity.")
    if provider == "greenhouse":
        title = item.get("title")
        location = (item.get("location") or {}).get("name")
    else:
        target = item.get("applyUrl")
        if not isinstance(target, str) or not apply_url_matches(apply_url, target, APPLY_HOSTS[provider]):
            raise ValueError("Missing official application path.")
        title = item.get("text")
        categories = item.get("categories") or {}
        locations = categories.get("allLocations")
        values = [categories.get("location"), *(locations if isinstance(locations, list) else [])]
        location = " / ".join(dict.fromkeys(value.strip() for value in values if isinstance(value, str) and value.strip()))
        if not location or location.casefold() == "remote":
            if item.get("country") == "IN":
                location = "Remote, India" if location else "India"
    return RawJobPosting(
        external_id=external_id, company_name=name,
        title=title.strip() if isinstance(title, str) else "",
        location_raw=location.strip() if isinstance(location, str) else None,
        source_url=apply_url, apply_url=apply_url,
    )


def _more_pages(payload, metadata, response):
    return any(
        data.get(key) for data in (payload, metadata)
        for key in ("next", "nextPage", "next_page", "nextCursor", "nextPageToken",
                    "hasMore", "has_more", "truncated", "pagination")
    ) or bool(re.search(r'rel\s*=\s*"?next\b', response.headers.get("link", ""), re.IGNORECASE))


def fetch_ats_snapshot(provider, token, parse_posting, config, client=None):
    result = ProviderFetchResult(provider_type=provider, observed_ids=set())
    if not valid_board_token(provider, token):
        result.completeness = "failed"
        result.warnings.append("Invalid validated board token.")
        return result
    host, endpoint = ENDPOINTS[provider]
    metadata_only = (config or {}).get("metadata_only") is True
    if metadata_only:
        if provider not in APPLY_HOSTS:
            result.completeness = "failed"
            result.warnings.append("Unsupported source for metadata-only collection.")
            return result
        if provider == "greenhouse":
            endpoint = "/v1/boards/{}/jobs"
    url = f"https://{host}{endpoint.format(token)}"
    name = (config or {}).get("company_name") or token.replace("-", " ").title()
    deadline = monotonic() + 45
    raw_count = 0
    for page in range(MAX_PAGES if provider == "lever" else 1):
        page_url = f"{url}&skip={page * PAGE_SIZE}&limit={PAGE_SIZE}" if provider == "lever" else url
        try:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("ATS snapshot deadline reached.")
            response = safe_http_get(
                page_url, timeout=min(remaining, 15), client=client, allowed_hosts=frozenset({host}),
            )
            if response.url.raw_path != httpx.URL(page_url).raw_path:
                raise ValueError("ATS response came from an unexpected board endpoint.")
            response.raise_for_status()
            if response.status_code == 206 or "content-range" in response.headers:
                result.warnings.append("ATS returned partial HTTP content.")
            payload = response.json()
            items = payload if provider == "lever" else (payload.get("jobs") if isinstance(payload, dict) else None)
            if not isinstance(items, list):
                raise TypeError("Unexpected ATS snapshot shape.")
        except (httpx.HTTPError, TypeError, ValueError, TimeoutError, OSError) as exc:
            result.warnings.append(f"ATS request incomplete ({type(exc).__name__}).")
            if not result.pages_read:
                result.completeness = "failed"
            return result
        result.pages_read += 1
        raw_count += len(items)
        for item in items:
            if not isinstance(item, dict):
                result.warnings.append("Invalid ATS row.")
                continue
            external_id = item.get("id") or (item.get("jobUrl") if provider == "ashby" else None)
            if isinstance(external_id, bool) or not isinstance(external_id, (int, str)) or not 0 < len(str(external_id).strip()) <= 255:
                result.warnings.append("Missing or invalid posting identity.")
                continue
            external_id = str(external_id).strip()
            if external_id in result.observed_ids:
                result.warnings.append("Repeated posting identity or page.")
                continue
            result.observed_ids.add(external_id)
            try:
                job = (_metadata_posting(provider, token, external_id, item, name) if metadata_only
                       else parse_posting(item, name))
                if not job.title or not job.source_url:
                    raise ValueError("Missing posting title or URL.")
                job.external_id = external_id
                if provider == "ashby":
                    address = (item.get("address") or {}).get("postalAddress") or {}
                    if isinstance(address.get("addressCountry"), str):
                        job.raw_metadata["work_location_country"] = address["addressCountry"]
                result.jobs.append(job)
            except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
                result.warnings.append("Malformed ATS posting fields.")

        if provider == "lever" and len(items) >= PAGE_SIZE:
            if len(items) > PAGE_SIZE or result.warnings:
                result.warnings.append("Lever pagination could not prove coverage.")
                return result
            continue
        envelope = payload if isinstance(payload, dict) else {}
        metadata = envelope.get("meta") if isinstance(envelope.get("meta"), dict) else {}
        total = metadata.get("total", envelope.get("total"))
        if isinstance(total, int) and not isinstance(total, bool):
            result.expected_count = total
        if total is not None and (result.expected_count is None or total != raw_count):
            result.warnings.append("ATS reported count differs from observed rows.")
        if provider == "greenhouse" and result.expected_count is None:
            result.warnings.append("Greenhouse snapshot lacks a reported total.")
        if _more_pages(envelope, metadata, response):
            result.warnings.append("ATS indicates additional or truncated results.")
        if not result.observed_ids:
            result.warnings.append("Empty snapshot cannot establish absence.")
        if not result.warnings:
            result.completeness = "complete"
        return result
    result.warnings.append("ATS pagination limit reached before the final page.")
    return result
