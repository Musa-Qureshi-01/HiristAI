"""Isolated JobSpy (speedyapply/JobSpy) adapter with bounded results."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from math import isfinite
from typing import Any, Literal
from urllib.parse import urlsplit

from .contracts import ProviderFetchResult, RawJobPosting

PilotBoard = Literal["naukri", "indeed", "linkedin", "glassdoor", "bayt"]
FEED_BOARDS = frozenset({"glassdoor", "bayt"})
PILOT_BOARDS = frozenset({"naukri", "indeed", "linkedin"}) | FEED_BOARDS
PILOT_RESULT_LIMIT = 20


def _text(value: object, limit: int) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _https_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 1024:
        return None
    url = value.strip()
    if any(ord(char) <= 32 or char == "\\" for char in url):
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname and parts.username is None:
            return url
    except ValueError:
        pass
    return None


def _optional_int(value: object) -> int | None:
    """Convert a pandas numeric scalar without leaking NaN into the domain model."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return int(number) if isfinite(number) else None


def _optional_text(value: object, limit: int) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "nat", "none"} else text[:limit]


def _safe_diagnostic(value: object) -> str:
    text = str(value)[:512]
    text = re.sub(r"(?i)(https?://)([^/\s:@]+):([^@\s]+)@", r"\1[redacted]@", text)
    return re.sub(r"(?i)(token|key|secret|password)=([^&\s]+)", r"\1=[redacted]", text)


def _pilot_row(row: dict, board: PilotBoard) -> RawJobPosting | None:
    from pandas import isna

    external_id = _text(row.get("id"), 256)
    title = _text(row.get("title"), 512)
    company = _text(row.get("company"), 255)
    url = _https_url(row.get("job_url"))
    if _text(row.get("site"), 32) != board or not (external_id and title and company and url):
        return None
    if len(external_id) > 255:
        return None
    posted = row.get("date_posted")
    return RawJobPosting(
        external_id=external_id,
        title=title,
        company_name=company,
        source_url=url,
        apply_url=_https_url(row.get("job_url_direct")),
        location_raw=_text(row.get("location"), 255) or None,
        description_html_or_text=_text(row.get("description"), 64_000),
        remote_hint="remote" if row.get("is_remote") is True else None,
        employment_type_hint=_text(row.get("job_type"), 32) or None,
        posted_at=(
            datetime(posted.year, posted.month, posted.day, tzinfo=UTC)
            if isinstance(posted, date) and not isna(posted)
            else None
        ),
        raw_metadata={"site": board},
    )


def fetch_pilot_fixture(
    board: PilotBoard, query: str, *, fixture_scrape: Callable[..., object]
) -> ProviderFetchResult:
    """Exercise the public JobSpy result contract with an injected offline fixture."""
    from pandas import DataFrame

    if board not in PILOT_BOARDS or not isinstance(query, str):
        raise ValueError("Invalid JobSpy pilot board or search query.")
    query = query.strip()
    if not 1 <= len(query) <= 255:
        raise ValueError("Invalid JobSpy pilot search query.")
    result = ProviderFetchResult(provider_type="jobspy", strategy=f"jobspy:{board}")
    try:
        frame = fixture_scrape(
            site_name=[board],
            search_term=query,
            location="India",
            country_indeed="India",
            results_wanted=PILOT_RESULT_LIMIT,
            hours_old=72,
        )
    except Exception:  # noqa: BLE001 - third-party failures must not leak request details.
        result.completeness = "failed"
        result.board_outcome = "failed"
        result.warnings.append("provider_error")
        return result
    if not isinstance(frame, DataFrame) or not frame.columns.is_unique:
        result.completeness = "failed"
        result.board_outcome = "malformed"
        result.warnings.append("malformed_response")
        return result

    errors, warnings = (frame.attrs.get(key, {}) for key in ("errors", "warnings"))
    if not isinstance(errors, dict) or not isinstance(warnings, dict):
        result.completeness = "failed"
        result.board_outcome = "malformed"
        result.warnings.append("malformed_diagnostics")
        return result
    if error := errors.get(board):
        codes = ("response status code 403", "response status code 406", "response status code 429")
        blocked = isinstance(error, str) and any(code in error.lower() for code in codes)
        result.warnings.append("provider_blocked" if blocked else "provider_error")
    if warnings.get(board):
        result.warnings.append("provider_warning")
    required = {"site", "id", "title", "company", "job_url"}
    if not required.issubset(frame.columns) and (len(frame.index) or not result.warnings):
        result.completeness = "failed"
        result.board_outcome = "malformed"
        result.warnings.append("malformed_response")
        return result
    if len(frame.index) > PILOT_RESULT_LIMIT:
        result.warnings.append("result_limit_exceeded")
    result.observed_ids = set()
    for row in frame.head(PILOT_RESULT_LIMIT).to_dict(orient="records"):
        posting = _pilot_row(row, board)
        if posting is None:
            if "invalid_row" not in result.warnings:
                result.warnings.append("invalid_row")
        elif posting.external_id not in result.observed_ids:
            result.observed_ids.add(posting.external_id)
            result.jobs.append(posting)
    if not result.jobs and result.warnings:
        result.completeness = "failed"
        if "provider_blocked" in result.warnings:
            result.board_outcome = "blocked"
        elif "invalid_row" in result.warnings:
            result.board_outcome = "malformed"
        else:
            result.board_outcome = "failed"
    elif result.warnings:
        result.board_outcome = "partial"
    else:
        result.board_outcome = "success" if result.jobs else "empty"
    # A successful board search, including an empty one, never proves absence.
    return result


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
        if any(site in FEED_BOARDS for site in sites):
            raise ValueError("Glassdoor and Bayt require an approved feed.")
        location = cfg.get("location") or "India"
        results_wanted = min(int(cfg.get("results_wanted", 20)), 50)
        hours_old = int(cfg.get("hours_old", 72))
        board = sites[0] if len(sites) == 1 and sites[0] in PILOT_BOARDS else None
        result = ProviderFetchResult(
            provider_type=self.provider_type,
            strategy=f"jobspy:{board}" if board else None,
        )

        df = scrape_jobs(
            site_name=sites,
            search_term=board_token_or_url or None,
            offset=cfg.get("offset", 0),
            fetch_description=cfg.get("fetch_description", False),
            location=location,
            results_wanted=results_wanted,
            hours_old=hours_old,
            country_indeed=cfg.get("country_indeed", "India"),
            proxies=cfg.get("proxy"),
        )
        errors = df.attrs.get("errors", {}) if df is not None else {}
        warnings = df.attrs.get("warnings", {}) if df is not None else {}
        if isinstance(errors, dict):
            result.diagnostics["errors"] = {
                str(site)[:32]: _safe_diagnostic(error) for site, error in errors.items()
            }
            result.warnings.extend(f"provider_error:{site}" for site in errors)
        if isinstance(warnings, dict):
            result.diagnostics["warnings"] = {
                str(site)[:32]: _safe_diagnostic(warning)
                for site, warning in warnings.items()
            }
            result.warnings.extend(f"provider_warning:{site}" for site in warnings)
        if df is None or df.empty:
            result.diagnostics.update(raw_count=0, normalized_count=0, skipped_rows=0)
            if any("429" in str(error) or "403" in str(error) or "406" in str(error)
                   for error in errors.values()) if isinstance(errors, dict) else False:
                result.board_outcome = "blocked"
            elif result.warnings:
                result.board_outcome = "failed"
            else:
                result.board_outcome = "empty"
            result.completeness = "failed" if result.warnings else "complete"
            return result

        jobs: list[RawJobPosting] = []
        skipped_rows = 0
        for row in df.to_dict(orient="records"):
            url = _https_url(row.get("job_url")) or _https_url(row.get("job_url_direct"))
            if not url:
                skipped_rows += 1
                continue
            external_id = _optional_text(row.get("id") or url, 255)
            title = _optional_text(row.get("title"), 512)
            company = _optional_text(row.get("company"), 255)
            if not external_id or not title or not company:
                skipped_rows += 1
                continue
            posted = row.get("date_posted")
            posted_dt = None
            if hasattr(posted, "year") and str(posted).lower() != "nat":
                posted_dt = datetime(posted.year, posted.month, posted.day, tzinfo=UTC)
            try:
                posting = RawJobPosting(
                    external_id=external_id,
                    title=title,
                    company_name=company,
                    source_url=url,
                    apply_url=_https_url(row.get("job_url_direct")) or url,
                    location_raw=_optional_text(row.get("location"), 255) or None,
                    description_html_or_text=_optional_text(row.get("description"), 64_000),
                    remote_hint="remote" if row.get("is_remote") is True else None,
                    employment_type_hint=_optional_text(row.get("job_type"), 32) or None,
                    salary_min=_optional_int(row.get("min_amount")),
                    salary_max=_optional_int(row.get("max_amount")),
                    salary_currency=_optional_text(row.get("currency"), 16) or None,
                    posted_at=posted_dt,
                    raw_metadata={"site": row.get("site")},
                )
            except (TypeError, ValueError):
                skipped_rows += 1
                continue
            jobs.append(posting)
        result.jobs = jobs
        result.observed_ids = {job.external_id for job in jobs}
        result.diagnostics["raw_count"] = len(df.index)
        result.diagnostics["normalized_count"] = len(jobs)
        result.diagnostics["skipped_rows"] = skipped_rows
        if skipped_rows:
            result.warnings.append("invalid_row")
        blocked = any(
            any(code in str(error).lower() for code in ("429", "403", "406"))
            for error in errors.values()
        ) if isinstance(errors, dict) else False
        if blocked:
            result.board_outcome = "blocked" if not jobs else "partial"
        elif not jobs and skipped_rows:
            result.board_outcome = "malformed"
            result.completeness = "failed"
        elif result.warnings:
            result.board_outcome = "partial"
        else:
            result.board_outcome = "success"
        result.completeness = "partial" if result.warnings else "complete"
        return result
