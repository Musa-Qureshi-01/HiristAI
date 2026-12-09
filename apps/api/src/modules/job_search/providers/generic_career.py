"""Collect public company listings using verified, declarative extraction strategies."""

import asyncio
import hashlib
import json
from time import monotonic
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from pydantic import ValidationError

from ..discovery.normalization import canonicalize_url
from ..security import UnsafeUrlError, safe_http_get
from .ats_snapshots import _more_pages
from .contracts import ProviderFetchResult, RawJobPosting
from .generic_browser import browser_enabled, render_document
from .generic_config import GENERIC_PROVIDER, GenericConfig

MAX_BYTES = 2_000_000
MAX_PAGES = 10
MAX_ROWS = 1000
BLOCKED = {401, 403, 407, 429, 451}


class ExtractionDenied(ValueError):
    """Source permission or network boundary prevented extraction."""


def _value(item, path):
    if path:
        for key in path.split("."):
            item = item.get(key) if isinstance(item, dict) else None
    return item


def _element(parent, selector, attribute=None):
    node = parent.select_one(selector) if selector else None
    if node is None:
        return None
    return node.get(attribute) if attribute else node.get_text(" ", strip=True)


def _jsonld_nodes(document):
    nodes = []
    for script in document.find_all("script", type="application/ld+json", limit=MAX_ROWS + 1):
        data = json.loads(script.string or "")
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict):
                graph = item.get("@graph", [])
                if not isinstance(graph, list):
                    raise TypeError("Invalid JSON-LD graph.")
                nodes.extend([item, *graph])
    return [
        item for item in nodes if isinstance(item, dict)
        and ("JobPosting" == item.get("@type") or
             isinstance(item.get("@type"), list) and "JobPosting" in item["@type"])
    ]


def _extract(strategy, response, deadline):
    content = response.text
    if strategy.kind != "xhr" or content.lstrip().startswith("<"):
        document = BeautifulSoup(content, "html.parser")
        if document.select_one('input[type="password"], iframe[src*="captcha"], [data-sitekey], #challenge-form'):
            raise ExtractionDenied("Authentication or challenge page.")
    if strategy.kind == "xhr":
        payload = response.json()
        rows = _value(payload, strategy.items)
        if not isinstance(rows, list):
            raise ValueError("Configured XHR rows are missing.")
        next_page = _value(payload, strategy.next_page) if strategy.next_page else None
        if isinstance(payload, dict) and _more_pages(payload, {}, response) and not next_page:
            raise ValueError("Unmapped XHR continuation.")
        return rows, _value(payload, strategy.total), next_page
    if strategy.kind == "browser":
        content = render_document(content, min(10, deadline - monotonic()))
        document = BeautifulSoup(content, "html.parser")
    next_page = _element(document, strategy.next_page, "href")
    if strategy.next_page and document.select_one(strategy.next_page) and not next_page:
        raise ValueError("Pagination element lacks a usable URL.")
    if document.select_one('a[rel="next"], link[rel="next"]') and not next_page:
        raise ValueError("Unmapped next-page link.")
    rows = _jsonld_nodes(document) if strategy.kind == "jsonld" else document.select(strategy.rows, limit=MAX_ROWS + 1)
    return rows, _element(document, strategy.total), next_page


def _posting(row, strategy, page_url, company):
    country = None
    if strategy.kind == "xhr":
        title, link, location, description = (
            _value(row, field) if field else None
            for field in (strategy.title, strategy.url, strategy.location, strategy.description)
        )
    elif strategy.kind == "jsonld":
        title, link, description = (row.get(key) for key in ("title", "url", "description"))
        address = _value(row, "jobLocation.address")
        country = _value(address, "addressCountry")
        location = ", ".join(
            value for key in ("addressLocality", "addressRegion", "addressCountry")
            if isinstance(value := _value(address, key), str)
        )
    else:
        title, link, location, description = (
            _element(row, strategy.title), _element(row, strategy.url, "href"),
            _element(row, strategy.location), _element(row, strategy.description),
        )
    if not isinstance(title, str) or not title.strip() or not isinstance(link, str) or not link.strip():
        raise ValueError("Missing listing title or URL.")
    if len(link) > 1024 or any(ord(char) < 32 or char == "\\" for char in link):
        raise ValueError("Invalid listing URL.")
    url = canonicalize_url(urljoin(page_url, link))
    target = httpx.URL(url)
    if target.scheme != "https" or target.host != httpx.URL(page_url).host or target.userinfo or target.port not in {None, 443}:
        raise ValueError("Listing URL is outside the verified HTTPS origin.")
    return RawJobPosting(
        external_id=hashlib.sha256(url.encode()).hexdigest(), title=title.strip()[:512],
        source_url=url, company_name=company, location_raw=location[:255] if isinstance(location, str) else None,
        description_html_or_text=description[:64_000] if isinstance(description, str) else "",
        raw_metadata={"work_location_country": country} if isinstance(country, str) else {},
    )


def _snapshot(base, host, strategy, company, deadline, pace, *, permit_recovery=False):
    result = ProviderFetchResult(provider_type=GENERIC_PROVIDER, observed_ids=set(), strategy=strategy.kind)
    url = urljoin(base, strategy.path) if strategy.path else base
    visited = set()
    for _ in range(MAX_PAGES):
        if url in visited:
            result.warnings.append("Pagination repeated a page.")
            break
        visited.add(url)
        try:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("Extraction deadline elapsed.")
            response = safe_http_get(
                url, timeout=min(remaining, 15), max_bytes=MAX_BYTES, allowed_hosts=frozenset({host}),
                before_request=pace,
            )
            if response.status_code in BLOCKED:
                raise ExtractionDenied("Listing access was restricted.")
            response.raise_for_status()
            if response.status_code == 206 or "content-range" in response.headers:
                raise ValueError("Partial HTTP response.")
            rows, total, next_page = _extract(strategy, response, deadline)
            if _more_pages({}, {}, response) and not next_page:
                raise ValueError("Unmapped response pagination.")
            if len(rows) > MAX_ROWS - len(result.jobs):
                raise ValueError("Listing row budget exceeded.")
            if type(total) not in {int, str} or not str(total).isascii() or not str(total).isdecimal() or len(str(total)) > 6:
                result.warnings.append("Missing or invalid total count.")
                total = None
            else:
                total = int(total)
                if result.expected_count is not None and total != result.expected_count:
                    result.warnings.append("Listing total changed between pages.")
                result.expected_count = total
            result.pages_read += 1
            for row in rows:
                try:
                    job = _posting(row, strategy, str(response.url), company)
                    if job.external_id in result.observed_ids:
                        raise ValueError("Duplicate listing identity.")
                    result.jobs.append(job)
                    result.observed_ids.add(job.external_id)
                except (ValueError, httpx.InvalidURL):
                    result.warnings.append("Missing, duplicate or invalid listing fields.")
            if not next_page:
                if permit_recovery and strategy.kind == "html" and result.pages_read == 1 and not rows and total:
                    result.recovery_document = (str(response.url), response.text)
                if result.jobs and len(result.jobs) == total and not result.warnings:
                    result.completeness = "complete"
                else:
                    result.warnings.append("Observed listings do not establish complete coverage.")
                return result
            if not isinstance(next_page, str) or len(next_page) > 1024:
                raise ValueError("Invalid continuation URL.")
            url = urljoin(str(response.url), next_page)
        except (UnsafeUrlError, ExtractionDenied):
            result.quarantine_reason = "generic_destination_or_access_denied"
            result.completeness = "failed"
            result.warnings.append("Extraction stopped at the destination or access boundary.")
            return result
        except (httpx.HTTPError, RuntimeError, TypeError, ValueError, TimeoutError, OSError):
            result.warnings.append("Listing response or pagination was incomplete.")
            return result
    result.warnings.append("Listing page budget exhausted or pagination looped.")
    return result


class GenericCareerProvider:
    provider_type = GENERIC_PROVIDER

    def fetch_company_jobs(self, board_token_or_url, *, config=None):
        config = config or {}
        try:
            extraction = GenericConfig.model_validate(config.get("extraction"))
            host = httpx.URL(board_token_or_url).host
        except (ValidationError, httpx.InvalidURL):
            return ProviderFetchResult(provider_type=self.provider_type, completeness="failed",
                                       quarantine_reason="invalid_generic_configuration")

        deadline = monotonic() + 45
        interval = 60 / max(1, min(30, config.get("rate_limit_rpm", 30)))
        next_request = monotonic()

        async def pace():
            nonlocal next_request
            await asyncio.sleep(max(0, next_request - monotonic()))
            next_request = monotonic() + interval

        result = ProviderFetchResult(provider_type=self.provider_type, completeness="failed",
                                     warnings=["No permitted extraction strategy available."])
        for strategy in extraction.strategies:
            if strategy.kind == "browser" and not browser_enabled():
                continue
            result = _snapshot(
                board_token_or_url, host, strategy, config["company_name"], deadline, pace,
                permit_recovery=config.get("permit_recovery") is True,
            )
            if result.quarantine_reason or result.jobs:
                return result
        return result

    # General ingestion can resolve the registry entry but cannot use it.
    def fetch_jobs(self, board_token_or_url, *, config=None):
        raise ValueError("Generic extraction requires company-source validation and execution ownership.")
