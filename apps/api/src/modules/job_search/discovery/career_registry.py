"""Validate a curated employer's career source without collecting listings."""

import ipaddress
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit

import httpx
from pydantic import ValidationError

from ..providers.ats_snapshots import valid_board_token
from ..providers.generic_browser import browser_enabled
from ..providers.generic_config import GENERIC_PROVIDER, GenericConfig
from ..security import UnsafeUrlError, safe_http_get

ATS_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
}
ATS_API = {
    "greenhouse": ("boards-api.greenhouse.io", "/v1/boards/{}/jobs", "jobs"),
    "lever": ("api.lever.co", "/v0/postings/{}?mode=json", None),
    "ashby": ("api.ashbyhq.com", "/posting-api/job-board/{}", "jobs"),
}
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")


def normalize_domain(value: str) -> str:
    try:
        host = value.strip().rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Enter a valid employer domain.") from exc
    host = host.removeprefix("www.")
    if len(host) > 253 or "." not in host or not all(_LABEL.fullmatch(label) for label in host.split(".")):
        raise ValueError("Enter an employer hostname without a scheme, port or path.")
    if any(host == suffix or host.endswith(f".{suffix}") for suffix in ("greenhouse.io", "lever.co", "ashbyhq.com")):
        raise ValueError("Enter the employer domain rather than a shared ATS hostname.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host
    raise ValueError("An employer hostname is required.")


def https_host(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.port in (None, 443) and parsed.username is None:
            return parsed.hostname
    except ValueError:
        pass
    return None


def ats_board(url: str) -> tuple[str, str] | None:
    provider = ATS_HOSTS.get(https_host(url) or "")
    if not provider:
        return None
    parsed = urlsplit(url)
    path = parsed.path.strip("/").split("/")
    if provider == "greenhouse" and path in (["embed", "job_board"], ["embed", "job_board", "js"]):
        tokens = parse_qs(parsed.query).get("for", [])
        token = tokens[0] if len(tokens) == 1 else ""
    elif len(path) == 1:
        token = path[0]
    else:
        return None
    return (provider, token) if valid_board_token(provider, token) else None


class CareerLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        field = {"a": "href", "iframe": "src"}.get(tag)
        if field and len(self.links) < 512:
            link = dict(attrs).get(field)
            if link and len(link) <= 1024:
                self.links.append(link)


@dataclass(frozen=True)
class CareerValidation:
    state: str
    reason: str
    url: str | None = None
    board: tuple[str, str] | None = None


def _employer_page(url: str) -> str:
    # Caller-supplied redirect parameters are not evidence of employer ownership.
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def validate_career_source(domain: str, careers_url: str | None, *, ats_allowed: bool) -> CareerValidation:
    employer_hosts = frozenset({domain, f"www.{domain}", f"careers.{domain}", f"jobs.{domain}"})
    approved_hosts = employer_hosts | (ATS_HOSTS.keys() if ats_allowed else frozenset())
    submitted_board = ats_board(careers_url) if careers_url else None
    if careers_url and not submitted_board and https_host(careers_url) not in employer_hosts:
        return CareerValidation("quarantined", "unrelated_careers_url")
    home = f"https://{domain}/"
    url = _employer_page(careers_url) if careers_url and not submitted_board else home
    boards: set[tuple[str, str]] = set()
    visited: set[str] = set()
    evidence_url = url
    try:
        for _ in range(2):
            visited.add(url)
            response = safe_http_get(url, allowed_hosts=frozenset(approved_hosts), timeout=5, max_bytes=2_000_000)
            if response.status_code in {401, 403, 429}:
                return CareerValidation("quarantined", "access_blocked", evidence_url)
            if response.status_code == 404:
                return CareerValidation("pending", "careers_page_missing", evidence_url)
            response.raise_for_status()
            evidence_url = str(response.url)
            redirected_board = ats_board(evidence_url)
            if redirected_board:
                boards.add(redirected_board)
                break
            if https_host(evidence_url) not in employer_hosts:
                return CareerValidation("quarantined", "unrecognized_ats_redirect", evidence_url)
            parser = CareerLinks()
            parser.feed(response.text)
            links = [urljoin(evidence_url, link) for link in parser.links]
            boards.update(board for link in links if (board := ats_board(link)))
            if boards:
                break
            if careers_url and not submitted_board:
                break
            candidates = sorted({
                _employer_page(link) for link in links if https_host(link) in employer_hosts
                and re.search(r"(?:^|/)(?:careers|jobs|open-positions|join-us)(?:/|$)", urlsplit(link).path, re.IGNORECASE)
            } - visited)
            url = candidates[0] if candidates else urljoin(home, "careers")
            if url in visited:
                break

        if submitted_board and submitted_board not in boards:
            return CareerValidation("quarantined", "unsubstantiated_ats_board", evidence_url)
        if len(boards) > 1:
            return CareerValidation("quarantined", "ambiguous_ats_board", evidence_url)
        if not boards:
            return CareerValidation("pending", "generic_extraction_required", evidence_url)
        if not ats_allowed:
            return CareerValidation("pending", "ats_permission_required", evidence_url)
        provider, token = board = boards.pop()
        host, path, field = ATS_API[provider]
        probe = safe_http_get(f"https://{host}{path.format(token)}", allowed_hosts=frozenset({host}), timeout=5, max_bytes=2_000_000)
        if probe.status_code in {401, 403, 429}:
            return CareerValidation("quarantined", "ats_access_blocked", evidence_url)
        probe.raise_for_status()
        payload = probe.json()
        if field and isinstance(payload, dict):
            payload = payload.get(field)
        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            return CareerValidation("pending", "unexpected_ats_response", evidence_url)
        return CareerValidation("validated", "official_ats_confirmed", evidence_url, board)
    except UnsafeUrlError:
        return CareerValidation("quarantined", "destination_policy_denied", evidence_url)
    except (httpx.HTTPError, TimeoutError, ValueError):
        return CareerValidation("pending", "validation_unavailable", evidence_url)


def eligible_company_source(company, source, *, retry=False) -> bool:
    """Registry eligibility for M4. This predicate grants no execution permission."""
    evidence = source.official_domain_evidence or {}
    permission = source.permission_metadata or {}
    metadata_only = (company.career_validation or {}).get("metadata_only") is True
    config = source.config or {}
    if metadata_only != (config.get("metadata_only") is True) or (
        metadata_only and (source.provider_type not in {"greenhouse", "lever"} or config.get("india_technical_only") is not True)
    ):
        return False
    if source.provider_type == GENERIC_PROVIDER:
        try:
            extraction = GenericConfig.model_validate(config.get("extraction"))
        except ValidationError:
            return False
        source_supported = (
            source.board_token_or_url == evidence.get("observed_url")
            and https_host(source.board_token_or_url) in {
                company.registry_domain_key, f"www.{company.registry_domain_key}",
                f"jobs.{company.registry_domain_key}", f"careers.{company.registry_domain_key}",
            }
            and len(extraction.strategies) == 1
            and (extraction.strategies[0].kind != "browser" or browser_enabled())
            and bool(permission.get("generic_extraction_allowed"))
        )
    else:
        source_supported = (
            source.provider_type in ATS_API and valid_board_token(source.provider_type, source.board_token_or_url)
            and bool(permission.get("ats_api_allowed"))
        )
    return (
        company.enabled and company.career_source_status == "ready"
        and source.company_id == company.id and source.source_kind == "company_career"
        and source.validation_state == "validated" and source.configuration_version > 0
        and source_supported
        and (source.health_status == "healthy" or (retry and source.health_status == "degraded"))
        and evidence.get("domain") == company.registry_domain_key
        and bool(evidence.get("domain_reference") and evidence.get("observed_url"))
        and bool(permission.get("reference"))
    )
