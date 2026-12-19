"""Deterministic evidence checks over bounded, offline page fixtures."""

import ipaddress
import json
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..discovery.company_classification import role_category
from ..discovery.jobspy_technical import technical_degree_requirement
from ..providers.contracts import RawJobPosting

BOARD_HOSTS = {
    "naukri": frozenset({"www.naukri.com", "naukri.com"}),
    "indeed": frozenset({"in.indeed.com", "www.indeed.com", "secure.indeed.com"}),
    "linkedin": frozenset({"www.linkedin.com", "in.linkedin.com", "linkedin.com"}),
    "glassdoor": frozenset({"www.glassdoor.co.in", "www.glassdoor.com", "glassdoor.co.in", "glassdoor.com"}),
    "bayt": frozenset({"www.bayt.com", "bayt.com"}),
}
BOARD_LABELS = {
    "naukri": "Naukri", "indeed": "Indeed India", "linkedin": "LinkedIn India",
    "glassdoor": "Glassdoor India", "bayt": "Bayt India",
}
_JOB_PATH = re.compile(r"/(?:careers?|jobs?|positions?|openings?|requisitions?)(?:/[^/]+)*/[^/]+$")
_GENERIC_JOB_PATHS = frozenset({
    "all", "apply", "careers", "job-search", "jobs", "list", "open-positions",
    "openings", "positions", "search", "vacancies", "view-all",
})
_LOGIN = frozenset({"/login", "/signin", "/uas/login", "/authwall", "/account/login"})
_CLOSED = frozenset({"job closed", "job expired", "no longer accepting applications", "position filled"})


@dataclass(frozen=True)
class PageFixture:
    url: str
    body: str = ""
    status: int | None = 200
    content_type: str = "text/html"
    redirects: tuple[str, ...] = ()


@dataclass(frozen=True)
class OpeningIdentity:
    host: str
    employer: str
    title: str
    geography: str
    url: str
    requisition_id: str | None


@dataclass(frozen=True)
class Verification:
    listing_status: str
    listing_reason: str
    identity: OpeningIdentity | None = None
    path_status: str = "candidate"
    path_reason: str = "no_apply_link"
    apply_url: str | None = None
    label: str | None = None
    destination_hosts: tuple[str, ...] = ()


def _key(value: object) -> str:
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def fixture_url(url: str) -> str:
    if len(url) > 1024 or any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in url):
        raise ValueError("invalid_destination")
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "https" or parts.port not in (None, 443) or parts.username is not None
        or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
        or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid"))
        or host in {"metadata.goog"}
        or re.search(r"(?i)%2f|%5c|%2e|%25|(?:^|/)\.{1,2}(?:/|$)", parts.path)
    ):
        raise ValueError("invalid_destination")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not re.search(r"[a-z]", host.rsplit(".", 1)[1]):
            raise ValueError("invalid_destination") from None
    else:
        raise ValueError("invalid_destination")
    return urlunsplit(("https", host, parts.path or "/", parts.query, ""))


def _identity_url(url: str) -> str | None:
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    # Only explicitly known analytics parameters can be removed from an identity URL.
    params = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_")]
    if not _JOB_PATH.fullmatch(path) or path.rsplit("/", 1)[-1].lower() in _GENERIC_JOB_PATHS or params:
        return None
    return urlunsplit(("https", parts.netloc, path, "", ""))


def _inspect(page: PageFixture | None, start: str, hosts: frozenset[str]):
    try:
        if page is not None and len(page.redirects) > 3:
            raise ValueError("invalid_redirect")
        redirects = page.redirects if page is not None else ()
        targets = [fixture_url(start), *(fixture_url(url) for url in redirects)]
        if page is not None and fixture_url(page.url) != targets[-1]:
            raise ValueError("invalid_redirect")
        target_hosts = tuple(urlsplit(url).netloc for url in targets)
        if any(host not in hosts for host in target_hosts):
            raise ValueError("invalid_destination")
    except ValueError:
        return "failed", "invalid_destination", None, (), None
    if page is None:
        return "temporary", "no_response", None, target_hosts, None
    if page.status in {404, 410}:
        return "failed", "closed", None, target_hosts, targets[-1]
    if page.status != 200:
        return "temporary", "inconclusive_http", None, target_hosts, targets[-1]
    if len(page.body.encode("utf-8")) > 512_000 or page.content_type.split(";")[0].strip().lower() != "text/html":
        return "temporary", "unsupported_response", None, target_hosts, targets[-1]
    doc = BeautifulSoup(page.body, "html.parser")
    notice = doc.select_one("[data-job-status]") or doc.select_one("main h1")
    status = _key(notice.get("data-job-status") or notice.get_text(" ", strip=True)) if notice else ""
    if status in _CLOSED or status in {"closed", "expired"}:
        return "failed", "closed", None, target_hosts, targets[-1]
    return "ok", "available", doc, target_hosts, targets[-1]


def _posting(doc) -> dict:
    records = []
    for node in doc.find_all("script", type="application/ld+json", limit=16):
        try:
            value = json.loads(node.string or "")
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict) and value.get("@type") == "JobPosting":
            records.append(value)
    return records[0] if len(records) == 1 else {}


def _company(data: dict) -> str:
    org = data.get("hiringOrganization")
    return _key(org.get("name")) if isinstance(org, dict) else ""


def _requisition(data: dict) -> str | None:
    identifier = data.get("identifier")
    value = identifier.get("value") if isinstance(identifier, dict) else None
    value = value.strip() if isinstance(value, str) else ""
    return value if 0 < len(value) <= 255 and value.isprintable() else None


def _geography(data: dict) -> str | None:
    region = data.get("applicantLocationRequirements")
    eligible = isinstance(region, dict) and _key(region.get("name")) in {"india", "worldwide"}
    if _key(data.get("jobLocationType")) == "telecommute":
        return "remote:india" if eligible else None
    if region is not None and not eligible:
        return None
    location = data.get("jobLocation")
    address = location.get("address") if isinstance(location, dict) else None
    if isinstance(address, dict) and _key(address.get("addressCountry")) in {"in", "ind", "india"}:
        locality = _key(address.get("addressLocality"))
        locality = {"bangalore": "bengaluru", "gurgaon": "gurugram"}.get(locality, locality)
        return f"india:{locality}" if locality and len(locality) <= 240 else None
    return None


def _explicitly_outside_india(data: dict) -> bool:
    region = data.get("applicantLocationRequirements")
    location = data.get("jobLocation")
    address = location.get("address") if isinstance(location, dict) else None
    allowed = _key(region.get("name")) if isinstance(region, dict) else ""
    if allowed and allowed not in {"india", "worldwide"}:
        return True
    if _key(data.get("jobLocationType")) == "telecommute":
        return False
    country = _key(address.get("addressCountry")) if isinstance(address, dict) else ""
    return bool(country and country not in {"in", "ind", "india"})


def _same_fields(data: dict, employer: str, title: str) -> bool:
    return _company(data) == employer and _key(data.get("title")) == title


def _board_listing(board: str, url: str) -> bool:
    parts = urlsplit(url)
    if board == "indeed":
        keys = [v for k, v in parse_qsl(parts.query) if k == "jk"]
        return parts.path == "/viewjob" and len(keys) == 1 and bool(re.fullmatch(r"[a-zA-Z0-9]+", keys[0]))
    if board == "linkedin":
        return bool(re.fullmatch(r"/jobs/view/(?:[\w-]*-)?[0-9]+/?", parts.path))
    if board == "glassdoor":
        ids = [value for key, value in parse_qsl(parts.query) if key == "jl"]
        return (
            parts.path.lower().startswith("/job-listing/")
            and len(ids) == 1 and bool(re.fullmatch(r"[0-9]+", ids[0]))
        )
    if board == "bayt":
        return bool(re.fullmatch(r"/(?:en|ar)/[\w-]+/jobs/[\w-]+-[0-9]+/?", parts.path))
    return bool(re.fullmatch(r"/job-listings-[\w-]*[0-9]+/?", parts.path))


def verify_fixture(
    board: str, raw: RawJobPosting, *, employer_host: str | None, employer_url: str | None,
    listing: PageFixture | None, employer_page: PageFixture | None, apply_page: PageFixture | None,
) -> Verification:
    board_hosts = BOARD_HOSTS[board]
    hosts = board_hosts | ({employer_host} if employer_host else set())
    try:
        start = fixture_url(raw.source_url)
    except ValueError:
        return Verification("expired", "invalid_destination")
    if not _board_listing(board, start):
        return Verification("unverified", "unproven_board_opening")
    state, reason, doc, _, final = _inspect(listing, start, board_hosts)
    if state != "ok":
        return Verification("expired" if state == "failed" else "temporarily_failed", reason)
    if final != start:
        if urlsplit(final).path in _LOGIN:
            return Verification("temporarily_failed", "listing_login")
        return Verification("expired", "listing_destination_mismatch")
    data = _posting(doc)
    if not _company(data) or not _key(data.get("title")):
        return Verification("temporarily_failed", "missing_listing_evidence")
    company, title = _key(raw.company_name), _key(raw.title)
    if not _same_fields(data, company, title):
        return Verification("expired", "listing_identity_mismatch")
    if role_category(raw.title) == "other" and technical_degree_requirement(raw) is None:
        return Verification("expired", "role_out_of_scope")
    geography = _geography(data)
    if not geography:
        if _explicitly_outside_india(data):
            return Verification("expired", "invalid_india_geography")
        return Verification("temporarily_failed", "missing_geography_evidence")
    identity = OpeningIdentity("", company, title, geography, "", None)
    if employer_host and employer_url:
        identity, rejection = _employer_identity(
            data, employer_host, employer_url, employer_page, company, title, geography,
        )
        if rejection:
            return rejection
    return _verify_apply(board, doc, apply_page, start, frozenset(hosts), identity)


def _employer_identity(data, employer_host, employer_url, employer_page, company, title, geography):
    if employer_host in frozenset().union(*BOARD_HOSTS.values()):
        return None, Verification("unverified", "unproven_employer")
    try:
        employer_start = fixture_url(employer_url)
    except ValueError:
        return None, Verification("expired", "invalid_destination")
    state, reason, employer_doc, _, employer_final = _inspect(
        employer_page, employer_start, frozenset({employer_host})
    )
    if state != "ok":
        return None, Verification("expired" if state == "failed" else "temporarily_failed", reason)
    identity_url = _identity_url(employer_final)
    original_identity_url = _identity_url(employer_start)
    employer_data = _posting(employer_doc)
    if not identity_url or identity_url != original_identity_url:
        return None, Verification("unverified", "unproven_employer_opening")
    if not _company(employer_data) or not _key(employer_data.get("title")):
        return None, Verification("temporarily_failed", "missing_employer_evidence")
    if not _same_fields(employer_data, company, title) or _geography(employer_data) != geography:
        return None, Verification("expired", "employer_identity_or_geography_mismatch")
    advertised_url = data.get("sameAs")
    try:
        if not isinstance(advertised_url, str) or _identity_url(fixture_url(advertised_url)) != identity_url:
            return None, Verification("unverified", "unlinked_employer_opening")
    except ValueError:
        return None, Verification("expired", "invalid_destination")
    return OpeningIdentity(
        employer_host, company, title, geography, identity_url, _requisition(employer_data),
    ), None


def _verify_apply(board, doc, apply_page, start, hosts, identity):
    board_hosts = BOARD_HOSTS[board]
    links = _apply_hrefs(doc)
    if len(links) != 1:
        return Verification("verified", "opening_confirmed", identity, "failed", "apply_missing")
    try:
        link = fixture_url(urljoin(start, links[0]))
    except ValueError:
        return Verification("verified", "opening_confirmed", identity, "failed", "invalid_destination")
    state, reason, apply_doc, destinations, destination = _inspect(apply_page, link, hosts)
    if state == "ok":
        parts = urlsplit(destination)
        if parts.path.rstrip("/") in _LOGIN:
            handoffs = [v for k, v in parse_qsl(parts.query) if k in {"returnTo", "redirect", "next"}]
            state, reason = (
                ("ok", "job_specific_login") if len(handoffs) == 1
                and urljoin(destination, handoffs[0]) == start and parts.netloc in board_hosts
                else ("temporary", "generic_login")
            )
        else:
            target_data = _posting(apply_doc)
            same_url = destination == start or _identity_url(destination) == identity.url
            if same_url and (not _company(target_data) or not _key(target_data.get("title"))):
                state, reason = "temporary", "missing_destination_evidence"
            elif (
                not same_url or not _same_fields(target_data, identity.employer, identity.title)
                or _geography(target_data) != identity.geography
                or (
                    parts.netloc == identity.host and identity.requisition_id is not None
                    and _requisition(target_data) != identity.requisition_id
                )
            ):
                state, reason = "failed", "apply_destination_mismatch"
            else:
                reason = "opening_confirmed"
    path_status = {"ok": "verified", "failed": "failed", "temporary": "temporarily_failed"}[state]
    label = (
        "the company careers site" if destinations and destinations[-1] == identity.host
        else BOARD_LABELS[board]
    )
    return Verification(
        "verified", "opening_confirmed", identity, path_status, reason, link, label, destinations,
    )


def _apply_hrefs(doc) -> list[str]:
    marked = doc.select("a[data-job-apply][href]", limit=8)
    links = marked or [
        link for link in doc.find_all("a", href=True, limit=300)
        if _key(link.get_text(" ", strip=True)) in {"apply", "apply now", "apply on company site"}
    ]
    return list(dict.fromkeys(str(link["href"]) for link in links))
