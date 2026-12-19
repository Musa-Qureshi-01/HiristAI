"""Offline-ready adapters for documented remote job feeds.

These adapters intentionally require an explicitly injected mock transport. They are
registered separately from live discovery until staging and release are approved.
Feed traversal completion is not authoritative evidence of listing closure.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
from xml.etree.ElementTree import ParseError

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from ..security import safe_http_get, safe_http_get_fixture, sanitize_external_html
from .contracts import ProviderFetchResult, RawJobPosting

MAX_PAGES = 5
MAX_BYTES = 8 * 1024 * 1024
MAX_CURSOR_LENGTH = 2048
MAX_ROWS = 250
MAX_DESCRIPTION = 64_000
MAX_TIMEOUT = 10.0
RUN_TIMEOUT = 45.0


def _text(value, limit, *, required=False):
    if not isinstance(value, str):
        if required:
            raise ValueError("Missing text field.")
        return None
    value = value.strip()
    if required and not value:
        raise ValueError("Empty text field.")
    return value[:limit] or None


def _identity(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise TypeError("Invalid listing identity.")
    value = str(value)
    if not value.strip() or value != value.strip() or len(value) > 255 or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid listing identity.")
    return value


def validate_feed_url(value, *, hosts=None, path=None):
    """Validate URL syntax without rewriting attribution or making a request."""
    if (not isinstance(value, str) or not 0 < len(value) <= 1024
            or any(ord(c) <= 32 or ord(c) == 127 for c in value) or "\\" in value):
        raise ValueError("Invalid listing URL.")
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.port not in (None, 443) or (hosts is not None and parsed.hostname not in hosts)
            or (path is not None and not re.fullmatch(path, parsed.path))):
        raise ValueError("Invalid listing URL.")
    if parsed.hostname == "localhost" or "." not in parsed.hostname:
        raise ValueError("Invalid listing host.")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        return value
    raise ValueError("Literal addresses are not listing hosts.")


def _list(value):
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > 300:
        raise ValueError("Invalid list field.")
    if any(not isinstance(item, str) or not item.strip() or len(item) > 255 for item in value):
        raise ValueError("Invalid list item.")
    return value


def _strings(value):
    if isinstance(value, str):
        return [_text(value, 255)] if value.strip() else []
    return _list(value)


def _date(value, *, rss=False):
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, UTC)
        if isinstance(value, str):
            date = parsedate_to_datetime(value) if rss else datetime.fromisoformat(value)
            if date.tzinfo is None:
                raise ValueError("Missing timezone.")
            return date.astimezone(UTC)
    except (TypeError, ValueError, OverflowError, OSError):
        raise ValueError("Invalid timestamp.") from None
    raise ValueError("Invalid timestamp.")


def _amount(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("Invalid salary amount.")
    if not 0 <= value <= 2_147_483_647:
        raise ValueError("Invalid salary amount.")
    return value or None


def _salary(minimum, maximum, currency):
    low, high = _amount(minimum), _amount(maximum)
    if low is not None and high is not None and low > high:
        raise ValueError("Invalid salary range.")
    currency = currency.upper() if isinstance(currency, str) and re.fullmatch(r"[A-Za-z]{3}", currency) else None
    # The shared DTO currently stores integer pay amounts. Preserve fractional
    # values in the provider metadata instead of rounding hourly compensation.
    return {
        "salary_min": int(low) if low is not None and low == int(low) else None,
        "salary_max": int(high) if high is not None and high == int(high) else None,
        "salary_currency": currency,
    }


def _description(value):
    return sanitize_external_html(_text(value, MAX_DESCRIPTION) or "")[:MAX_DESCRIPTION]


def _metadata(provider, attribution, apply_policy, **fields):
    return {
        "site": provider,
        "source_attribution": attribution,
        "apply_policy": apply_policy,
        "application_verification": "unverified",
        **fields,
    }


def _expiry(value):
    date = _date(value)
    return date.isoformat() if date else None


def validate_feed_cursor(value):
    if value is None:
        return None
    if (not isinstance(value, str) or not value or len(value) > MAX_CURSOR_LENGTH
            or any(ord(c) <= 32 or ord(c) == 127 for c in value)):
        raise ValueError("Invalid cursor.")
    return value


def _page_rows(payload, limit):
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise TypeError("Invalid feed envelope.")
    rows = payload["jobs"]
    if len(rows) > limit:
        raise ValueError("Feed exceeded page limit.")
    return rows


class RemoteFeedProvider:
    """Shared bounded traversal; all output remains staged and unverified."""

    endpoint: str
    provider_type: str
    page_size: int
    paginated = False
    media_types = frozenset({"application/json"})

    def __init__(self, *, fixture_transport: httpx.MockTransport | None = None, live: bool = False,
                 india_targeted: bool = False):
        if fixture_transport is not None and not isinstance(fixture_transport, httpx.MockTransport):
            raise TypeError("Remote feed transport must be an offline fixture.")
        self._fixture_transport = fixture_transport
        self._live = live and fixture_transport is None
        self._india_targeted = india_targeted

    def page_url(self, cursor):
        if cursor is not None:
            raise ValueError("This feed has no cursor.")
        return self.endpoint

    def parse_page(self, response):
        raise NotImplementedError

    def parse_posting(self, item):
        raise NotImplementedError

    def fetch_jobs(self, board_token_or_url: str, *, config=None) -> ProviderFetchResult:
        result = ProviderFetchResult(
            provider_type=self.provider_type, strategy=f"remote_feed:{self.provider_type}",
            observed_ids=set(), completeness="failed", board_outcome="failed",
            diagnostics={"traversal_complete": False, "raw_count": 0},
        )
        # M1 is fixture-only. No runtime config can turn these adapters on.
        if self._fixture_transport is None and not self._live:
            result.warnings.append("remote_feed_disabled")
            return result
        if board_token_or_url != self.endpoint:
            result.warnings.append("invalid_feed_endpoint")
            return result
        options = {} if config is None else config
        try:
            if not isinstance(options, dict) or options.keys() - {"cursor", "recent_cursors", "max_pages"}:
                raise ValueError("Invalid feed options.")
            limit = options.get("max_pages", 1)
            if type(limit) is not int or not 1 <= limit <= MAX_PAGES:
                raise ValueError("Invalid page limit.")
            cursor = validate_feed_cursor(options.get("cursor"))
            history = options.get("recent_cursors", [])
            if not isinstance(history, list) or len(history) > 100:
                raise ValueError("Invalid cursor history.")
            seen_cursors = {validate_feed_cursor(item) for item in history}
            if None in seen_cursors or cursor in seen_cursors:
                raise ValueError("Repeated or invalid starting cursor.")
            if not self.paginated and (cursor is not None or history):
                raise ValueError("Unexpected cursor.")
        except (TypeError, ValueError):
            result.warnings.append("invalid_feed_configuration")
            return result

        deadline = monotonic() + RUN_TIMEOUT
        result.diagnostics["next_cursor"] = cursor
        hosts = frozenset({urlsplit(self.endpoint).hostname})
        for _ in range(limit):
            try:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("Feed deadline reached.")
                request_url = self.page_url(cursor)
                if self._live:
                    response = safe_http_get(request_url, allowed_hosts=hosts,
                                             timeout=min(remaining, MAX_TIMEOUT), max_bytes=MAX_BYTES)
                else:
                    response = safe_http_get_fixture(
                        request_url, fixture_transport=self._fixture_transport, allowed_hosts=hosts,
                        timeout=min(remaining, MAX_TIMEOUT), max_bytes=MAX_BYTES,
                    )
                if response.url.raw_path != httpx.URL(request_url).raw_path:
                    raise ValueError("Unexpected feed endpoint.")
                if response.status_code in {401, 403, 429}:
                    result.board_outcome = "blocked"
                    result.warnings.append("provider_blocked")
                    retry_after = response.headers.get("retry-after")
                    if retry_after and len(retry_after) <= 128:
                        result.diagnostics["retry_after"] = retry_after
                    return result
                if response.status_code != 200 or "content-range" in response.headers:
                    result.warnings.append("provider_error")
                    return result
                if response.headers.get("content-type", "").split(";", 1)[0].strip().lower() not in self.media_types:
                    raise ValueError("Unexpected feed content type.")
                rows, next_cursor, metadata = self.parse_page(response)
            except (httpx.HTTPError, ValueError, TypeError, OverflowError, TimeoutError,
                    OSError, DefusedXmlException, ParseError):
                result.warnings.append("malformed_or_unavailable_feed")
                if not result.pages_read:
                    result.board_outcome = "malformed"
                return result

            result.pages_read += 1
            result.completeness = "partial"
            result.board_outcome = "partial"
            result.diagnostics["raw_count"] += len(rows)
            result.diagnostics.update(metadata)
            if cursor is not None:
                seen_cursors.add(cursor)
            if next_cursor is not None and next_cursor in seen_cursors:
                result.warnings.append("repeated_cursor")
                return result
            if next_cursor is not None and not rows:
                result.warnings.append("empty_continuation_page")
                return result

            page_postings = {}
            for item in rows:
                try:
                    posting = self.parse_posting(item)
                    if posting.external_id in result.observed_ids:
                        result.diagnostics["duplicate_count"] = result.diagnostics.get("duplicate_count", 0) + 1
                        previous = page_postings.get(posting.external_id)
                        conflicting = (
                            self.paginated or previous is None or posting.title != previous.title
                            or posting.company_name != previous.company_name
                            or posting.location_raw != previous.location_raw
                            or urlsplit(posting.source_url).path != urlsplit(previous.source_url).path
                        )
                        if conflicting and "duplicate_listing" not in result.warnings:
                            result.warnings.append("duplicate_listing")
                        continue
                    result.observed_ids.add(posting.external_id)
                    page_postings[posting.external_id] = posting
                    result.jobs.append(posting)
                except (TypeError, ValueError, AttributeError, OverflowError):
                    if "invalid_row" not in result.warnings:
                        result.warnings.append("invalid_row")

            # Do not advance a future checkpoint past a damaged page.
            if result.warnings:
                return result
            result.diagnostics["next_cursor"] = next_cursor
            if next_cursor is None:
                result.diagnostics["traversal_complete"] = True
                result.board_outcome = "success" if result.jobs else "empty"
                return result
            cursor = next_cursor

        result.warnings.append("page_limit_reached")
        return result


class HimalayasProvider(RemoteFeedProvider):
    provider_type = "himalayas"
    endpoint = "https://himalayas.app/jobs/api"
    page_size = 20
    paginated = True

    def page_url(self, cursor):
        if self._india_targeted:
            page = 1 if cursor is None else int(cursor)
            if not 1 <= page <= 100_000:
                raise ValueError("Invalid India search page.")
            params = {"country": "IN", "timezone": "UTC+05:30", "sort": "recent", "page": page}
            return f"{self.endpoint}/search?{urlencode(params)}"
        params = {"limit": self.page_size}
        if cursor is not None:
            params["cursor"] = cursor
        return f"{self.endpoint}?{urlencode(params)}"

    def parse_page(self, response):
        payload = response.json()
        rows = _page_rows(payload, self.page_size)
        if self._india_targeted:
            page = int(parse_qs(urlsplit(str(response.url)).query)["page"][0])
            return rows, str(page + 1) if rows else None, {}
        if "nextCursor" not in payload:
            raise ValueError("Missing cursor state.")
        total = payload.get("totalCount")
        metadata = {"reported_total": total} if type(total) is int and total >= 0 else {}
        return rows, validate_feed_cursor(payload["nextCursor"]), metadata

    def parse_posting(self, item):
        apply = validate_feed_url(item.get("applicationLink"), hosts=frozenset({"himalayas.app"}),
                     path=r"/companies/[^/]+/jobs/[^/]+/?")
        countries = _list(item.get("locationRestrictions"))
        timezones = item.get("timezoneRestrictions")
        if timezones is not None:
            if not isinstance(timezones, list) or len(timezones) > 100:
                raise ValueError("Invalid timezone restrictions.")
            if any(type(offset) not in (int, float) or not -12 <= offset <= 14 for offset in timezones):
                raise ValueError("Invalid UTC offset.")
        return RawJobPosting(
            external_id=_identity(item.get("guid")), title=_text(item.get("title"), 512, required=True),
            company_name=_text(item.get("companyName"), 255, required=True),
            source_url=apply, apply_url=apply,
            location_raw=", ".join(countries)[:255] if countries else None,
            description_html_or_text=_description(item.get("description") or item.get("excerpt")),
            remote_hint="remote", employment_type_hint=_text(item.get("employmentType"), 32),
            posted_at=_date(item.get("pubDate")),
            **_salary(item.get("minSalary"), item.get("maxSalary"), item.get("currency")),
            raw_metadata=_metadata(
                self.provider_type, "Himalayas", "preserve_supplied_application_link",
                company_slug=_text(item.get("companySlug"), 255),
                country_restrictions=countries, timezone_restrictions=timezones,
                seniority=_strings(item.get("seniority")), categories=_list(item.get("categories")),
                salary_period=_text(item.get("salaryPeriod"), 32), expires_at=_expiry(item.get("expiryDate")),
                salary_min_raw=_amount(item.get("minSalary")), salary_max_raw=_amount(item.get("maxSalary")),
            ),
        )


class JobicyProvider(RemoteFeedProvider):
    provider_type = "jobicy"
    endpoint = "https://jobicy.com/api/jobs"
    page_size = 100
    paginated = True

    def page_url(self, cursor):
        params = {"count": self.page_size}
        if self._india_targeted:
            # The public location taxonomy has Worldwide and APAC, but no India slug.
            params["geo"] = "anywhere,apac"
        if cursor is not None:
            params["cursor"] = cursor
        return f"{self.endpoint}?{urlencode(params)}"

    def parse_page(self, response):
        payload = response.json()
        rows = _page_rows(payload, self.page_size)
        if payload.get("success") is False or type(payload.get("hasMore")) is not bool or "nextCursor" not in payload:
            raise ValueError("Missing or invalid cursor state.")
        cursor = validate_feed_cursor(payload["nextCursor"])
        if payload["hasMore"] != (cursor is not None):
            raise ValueError("Inconsistent cursor state.")
        return rows, cursor, {}

    def parse_posting(self, item):
        identity = _identity(item.get("id"))
        if not re.fullmatch(r"[1-9][0-9]{0,15}", identity):
            raise ValueError("Invalid Jobicy ID.")
        listing = validate_feed_url(item.get("url"), hosts=frozenset({"jobicy.com", "www.jobicy.com"}),
                       path=r"/jobs/[^/]+/?")
        numeric_prefix = re.match(r"/jobs/([0-9]+)(?:-|/|$)", urlsplit(listing).path)
        if numeric_prefix and numeric_prefix.group(1) != identity:
            raise ValueError("Jobicy listing identity mismatch.")
        geography = _strings(item.get("jobGeo"))
        employment = _strings(item.get("jobType"))
        minimum = item.get("salaryMin", item.get("annualSalaryMin"))
        maximum = item.get("salaryMax", item.get("annualSalaryMax"))
        period = _text(item.get("salaryPeriod"), 32)
        if period is None and ("annualSalaryMin" in item or "annualSalaryMax" in item):
            period = "annual"
        return RawJobPosting(
            external_id=identity, title=_text(item.get("jobTitle"), 512, required=True),
            company_name=_text(item.get("companyName"), 255, required=True),
            source_url=listing, apply_url=None,
            location_raw=", ".join(geography)[:255] if geography else None,
            description_html_or_text=_description(item.get("jobDescription") or item.get("jobExcerpt")),
            remote_hint="remote", employment_type_hint=employment[0][:32] if employment and len(employment) == 1 else None,
            posted_at=_date(item.get("pubDate")),
            **_salary(minimum, maximum, item.get("salaryCurrency")),
            raw_metadata=_metadata(
                self.provider_type, "Jobicy", "preserve_public_listing",
                geography=geography,
                industries=_strings(item.get("jobIndustry")),
                employment_types=employment, employment_type_slugs=_list(item.get("jobTypeSlugs")),
                seniority=_text(item.get("jobLevel"), 128), seniority_slugs=_list(item.get("jobLevelSlugs")),
                expires_at=_expiry(item.get("expiryDate")), salary_period=period,
                salary_min_raw=_amount(minimum), salary_max_raw=_amount(maximum),
                company_slug=_text(item.get("companySlug"), 255),
            ),
        )


class RemoteOKProvider(RemoteFeedProvider):
    provider_type = "remoteok"
    endpoint = "https://remoteok.com/api"
    page_size = MAX_ROWS

    def parse_page(self, response):
        payload = response.json()
        if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
            raise ValueError("Invalid Remote OK feed.")
        notice = _text(payload[0].get("legal"), 4096, required=True)
        rows = payload[1:]
        if len(rows) > self.page_size:
            raise ValueError("Feed exceeded page limit.")
        return rows, None, {"feed_terms_notice": notice}

    def parse_posting(self, item):
        identity = _identity(item.get("id"))
        if not re.fullmatch(r"[1-9][0-9]{0,31}", identity):
            raise ValueError("Invalid Remote OK ID.")
        listing = validate_feed_url(item.get("url"), hosts=frozenset({"remoteok.com", "www.remoteok.com"}),
                       path=rf"/remote-jobs/[^/]+-{identity}/?")
        apply = item.get("apply_url")
        if apply:
            apply = validate_feed_url(apply)
        location = _text(item.get("location"), 255)
        return RawJobPosting(
            external_id=identity, title=_text(item.get("position"), 512, required=True),
            company_name=_text(item.get("company"), 255, required=True),
            source_url=listing, apply_url=apply or None,
            location_raw=location, description_html_or_text=_description(item.get("description")),
            remote_hint="remote", posted_at=_date(item.get("date") or item.get("epoch")),
            **_salary(item.get("salary_min"), item.get("salary_max"), None),
            raw_metadata=_metadata(
                self.provider_type, "Remote OK", "preserve_listing_and_unverified_apply_url",
                geography=location, tags=_list(item.get("tags")), salary_period=None,
                salary_min_raw=_amount(item.get("salary_min")), salary_max_raw=_amount(item.get("salary_max")),
                provider_verified=item.get("verified") if type(item.get("verified")) is bool else None,
            ),
        )


class WeWorkRemotelyProvider(RemoteFeedProvider):
    provider_type = "weworkremotely"
    endpoint = "https://weworkremotely.com/remote-jobs.rss"
    page_size = MAX_ROWS
    media_types = frozenset({"application/rss+xml", "application/xml", "text/xml"})

    def parse_page(self, response):
        root = ElementTree.fromstring(response.content, forbid_dtd=True, forbid_entities=True, forbid_external=True)
        channel = root.find("channel") if root.tag == "rss" else None
        if channel is None:
            raise ValueError("Invalid RSS feed.")
        items = channel.findall("item")
        if len(items) > self.page_size:
            raise ValueError("Feed exceeded page limit.")
        rows = []
        for item in items:
            fields = {}
            for child in item:
                key = child.tag.rsplit("}", 1)[-1]
                if key in fields:
                    # RSS can repeat category tags; retain those separately.
                    if key == "category":
                        fields[key] = [*(_strings(fields[key]) or []), child.text or ""]
                    else:
                        raise ValueError("Ambiguous RSS field.")
                else:
                    fields[key] = child.text or ""
            rows.append(fields)
        return rows, None, {}

    def parse_posting(self, item):
        listing = validate_feed_url(item.get("link"), hosts=frozenset({"weworkremotely.com", "www.weworkremotely.com"}),
                       path=r"/remote-jobs/[^/]+/?")
        identity = _identity(item.get("guid"))
        title = _text(item.get("title"), 768, required=True)
        company = _text(item.get("company"), 255)
        if not company and ":" in title:
            company, title = title.split(":", 1)
        company = _text(company, 255, required=True)
        title = _text(title, 512, required=True)
        region = _text(item.get("region"), 255)
        return RawJobPosting(
            external_id=identity, title=title, company_name=company,
            source_url=listing, apply_url=None, location_raw=region,
            description_html_or_text=_description(item.get("description")),
            remote_hint="remote", employment_type_hint=_text(item.get("type"), 32),
            posted_at=_date(item.get("pubDate"), rss=True),
            raw_metadata=_metadata(
                self.provider_type, "We Work Remotely", "preserve_public_listing",
                geography=region, company_country=_text(item.get("country"), 255),
                company_state=_text(item.get("state"), 255), categories=_strings(item.get("category")),
                skills=_text(item.get("skills"), 1024),
            ),
        )

