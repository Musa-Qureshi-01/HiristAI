"""Fixture-only listing and application evidence for the four remote feeds."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..discovery.remote_eligibility import assess_remote_india, page_geography
from ..providers.contracts import RawJobPosting
from .jobspy_evidence import BOARD_HOSTS, PageFixture, _identity_url, _key, fixture_url

SOURCE_HOSTS = {
    "himalayas": frozenset({"himalayas.app"}),
    "jobicy": frozenset({"jobicy.com", "www.jobicy.com"}),
    "remoteok": frozenset({"remoteok.com", "www.remoteok.com"}),
    "weworkremotely": frozenset({"weworkremotely.com", "www.weworkremotely.com"}),
}
SOURCE_LINK_POLICIES = {
    "himalayas": ("Himalayas", "preserve_supplied_application_link"),
    "jobicy": ("Jobicy", "preserve_public_listing"),
    "remoteok": ("Remote OK", "preserve_listing_and_unverified_apply_url"),
    "weworkremotely": ("We Work Remotely", "preserve_public_listing"),
}
ALL_SOURCE_HOSTS = frozenset().union(*SOURCE_HOSTS.values())
NON_EMPLOYER_HOSTS = ALL_SOURCE_HOSTS | frozenset().union(*BOARD_HOSTS.values())
_LOGIN = re.compile(r"/(?:login|log-in|signin|sign-in|signup|sign-up|register|authwall|account|accounts)(?:/|$)", re.IGNORECASE)
_CLOSED = {
    "closed", "expired", "job closed", "job expired", "position filled",
    "no longer accepting applications", "this job is no longer available",
}
_APPLY_LABELS = {
    "apply", "apply now", "apply here", "apply for this job", "apply on company site",
    "apply on the company site", "apply on employer website", "apply on company website",
}
MAX_PAGE_BYTES = 512_000
_ATS_JOB_PATHS = {
    "jobs.lever.co": r"(/[A-Za-z0-9_-]+/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})(?:/apply)?/?",
    "jobs.ashbyhq.com": r"(/[A-Za-z0-9._-]+/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})(?:/application)?/?",
    "jobs.smartrecruiters.com": r"(/[A-Za-z0-9_-]+/[0-9]+(?:-[^/]+)?)/?",
    "apply.workable.com": r"(/[A-Za-z0-9_-]+/j/[A-Za-z0-9]+)(?:/apply)?/?",
}


@dataclass(frozen=True)
class EmployerIdentity:
    host: str
    employer: str
    title: str
    geography: str
    url: str
    requisition_id: str | None


@dataclass(frozen=True)
class RemoteEvidence:
    listing_status: str
    listing_reason: str
    application_status: str
    application_reason: str
    eligibility: dict
    identity: EmployerIdentity | None = None
    candidate_url: str | None = None
    application_target: str | None = None
    destination_hosts: tuple[str, ...] = ()
    expires_at: datetime | None = None


@dataclass(frozen=True)
class _Page:
    status: str
    reason: str
    final_url: str | None = None
    doc: BeautifulSoup | None = None
    hosts: tuple[str, ...] = ()


def expiry_at(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        date = datetime.fromisoformat(value)
        if len(value) == 10:
            return date.replace(tzinfo=UTC) + timedelta(days=1)
        return date.astimezone(UTC) if date.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def _route(url):
    parts = urlsplit(fixture_url(url))
    query = tuple(sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.startswith("utm_")))
    return parts.hostname.removeprefix("www."), parts.path.rstrip("/"), query


def _source_listing(source_id, posting):
    try:
        url = fixture_url(posting.source_url)
        parts = urlsplit(url)
        if parts.hostname not in SOURCE_HOSTS[source_id]:
            return False
        path = parts.path.rstrip("/")
        if source_id == "himalayas":
            match = re.fullmatch(r"/companies/([^/]+)/jobs/[^/]+", path)
            slug = posting.raw_metadata.get("company_slug")
            return bool(match and (not slug or match.group(1) == slug))
        if source_id == "jobicy":
            prefix = re.match(r"/jobs/([0-9]+)(?:-|$)", path)
            return bool(re.fullmatch(r"/jobs/[^/]+", path)) and (prefix is None or prefix.group(1) == posting.external_id)
        if source_id == "remoteok":
            return bool(re.fullmatch(r"/remote-jobs/[^/]+-" + re.escape(posting.external_id), path))
        if not re.fullmatch(r"/remote-jobs/[^/]+", path):
            return False
        # WWR currently publishes URL-shaped GUIDs; preserve opaque IDs for
        # older records, but reject a conflicting URL-shaped GUID.
        if posting.external_id.startswith("https://"):
            return _route(posting.external_id)[:2] == _route(posting.source_url)[:2]
        return True
    except (ValueError, TypeError):
        return False


def _inspect(start, page: PageFixture | None, allowed_hosts):
    try:
        first = fixture_url(start)
        if page is None:
            return _Page("temporarily_failed", "no_response")
        if len(page.redirects) > 3:
            raise ValueError("Too many redirects.")
        targets = [first, *(fixture_url(url) for url in page.redirects)]
        final = fixture_url(page.url)
        if final != targets[-1]:
            raise ValueError("Incomplete redirect evidence.")
        hosts = tuple(urlsplit(url).hostname for url in targets)
        if any(host not in allowed_hosts for host in hosts):
            raise ValueError("Unapproved destination.")
        if any(_LOGIN.search(urlsplit(url).path) for url in targets):
            return _Page("blocked", "account_gate", final, hosts=hosts)
    except (ValueError, TypeError, AttributeError):
        return _Page("unconfirmed", "invalid_destination")
    if page.status in {401, 403, 429}:
        return _Page("blocked", f"http_{page.status}", final, hosts=hosts)
    if page.status in {404, 410}:
        return _Page("expired", f"http_{page.status}", final, hosts=hosts)
    if page.status != 200:
        return _Page("temporarily_failed", "inconclusive_http", final, hosts=hosts)
    if (not isinstance(page.body, str) or len(page.body.encode("utf-8")) > MAX_PAGE_BYTES
            or page.content_type.split(";")[0].strip().lower() != "text/html"):
        return _Page("unconfirmed", "unsupported_response", final, hosts=hosts)
    doc = BeautifulSoup(page.body, "html.parser")
    heading = doc.select_one("main h1") or doc.find("h1")
    if heading and _key(heading.get_text(" ", strip=True)) in {"login", "log in", "sign in", "sign up", "register", "create an account"}:
        return _Page("blocked", "account_gate", final, hosts=hosts)
    marker = doc.select_one("[data-job-status]")
    notice = _key(marker.get("data-job-status")) if marker else ""
    if notice in _CLOSED or (heading and _key(heading.get_text(" ", strip=True)) in _CLOSED):
        return _Page("expired", "explicit_closure", final, hosts=hosts)
    return _Page("ok", "reachable", final, doc, hosts)


def _job_posting(doc):
    """Accept a single JobPosting record including common JSON-LD graph shapes."""
    if doc is None:
        return {}
    records = []

    def collect(value, depth=0):
        if depth > 3 or len(records) > 1:
            return
        if isinstance(value, list):
            for entry in value[:64]:
                collect(entry, depth + 1)
        elif isinstance(value, dict):
            kind = value.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if any(item in ("JobPosting", "https://schema.org/JobPosting", "http://schema.org/JobPosting") for item in kinds):
                records.append(value)
            elif "@graph" in value:
                collect(value["@graph"], depth + 1)

    for script in doc.find_all("script", type="application/ld+json", limit=16):
        try:
            collect(json.loads(script.string or ""))
        except (ValueError, RecursionError):
            continue
    return records[0] if len(records) == 1 else {}


def _same_posting(data, posting):
    org = data.get("hiringOrganization")
    return (
        isinstance(org, dict) and bool(_key(org.get("name"))) and bool(_key(data.get("title")))
        and _key(org["name"]) == _key(posting.company_name) and _key(data["title"]) == _key(posting.title)
    )


def _requisition(data):
    identifier = data.get("identifier")
    value = identifier.get("value") if isinstance(identifier, dict) else None
    if type(value) is int and value > 0:
        value = str(value)
    if isinstance(value, str) and 0 < len(value.strip()) <= 255 and value.isprintable():
        return value.strip()
    return None


def _specific_employer_url(url, employer_hosts):
    try:
        url = fixture_url(url)
        if len(url.encode("utf-8")) > 1024:
            return None
        parts = urlsplit(url)
        if parts.hostname not in employer_hosts:
            return None
        if any(not key.startswith("utm_") for key, _ in parse_qsl(parts.query, keep_blank_values=True)):
            return None
        # Existing ATS integrations expose stable company-scoped posting IDs
        # without a generic /jobs/ path. Only their exact documented shapes
        # qualify, and the source-provided candidate link is still untouched.
        ats_path = _ATS_JOB_PATHS.get(parts.hostname)
        if ats_path:
            match = re.fullmatch(ats_path, parts.path)
            return urlunsplit(("https", parts.netloc, match.group(1), "", "")) if match else None
        return _identity_url(url)
    except (ValueError, TypeError, AttributeError):
        return None


def _employer_identity(data, posting, url, employer_hosts):
    identity_url = _specific_employer_url(url, employer_hosts)
    geography = page_geography(data)
    if not identity_url or not _same_posting(data, posting) or not geography.scope_key:
        return None
    return EmployerIdentity(
        urlsplit(identity_url).hostname, _key(posting.company_name), _key(posting.title),
        geography.scope_key, identity_url, _requisition(data),
    )


def _application_hrefs(doc, base):
    marked = doc.select("a[data-job-apply][href], a.apply-btn--locked[href]", limit=8)
    links = marked or [
        node for node in doc.find_all("a", href=True, limit=300)
        if _key(node.get_text(" ", strip=True)) in _APPLY_LABELS
    ]
    urls = []
    for node in links:
        # Preserve a fragment as a provider-mediated action, never an employer path.
        target = urljoin(base, str(node["href"]))
        urls.append(target)
    return list(dict.fromkeys(urls))


def _has_application_form(doc, page_url, employer_hosts):
    """A job-specific page must expose a genuine application form."""
    for form in doc.find_all("form", limit=16):
        if form.has_attr("hidden") or form.get("aria-hidden") == "true":
            continue
        markers = " ".join([str(form.get("id", "")), " ".join(form.get("class", []))]).lower().replace("_", "-")
        email = applicant = resume = False
        for field in form.find_all("input", limit=64):
            if field.has_attr("disabled") or field.has_attr("readonly") or field.get("type") == "hidden":
                continue
            name = str(field.get("name") or field.get("id") or "").lower()
            email |= name in {"email", "job_application[email]"} or field.get("type") == "email"
            applicant |= name in {"name", "first_name", "first-name", "full_name", "last_name"}
            resume |= "resume" in name or "cv" == name
        submit = any(not button.has_attr("disabled") and (
            button.get("type", "submit") == "submit" if button.name == "button" else button.get("type") == "submit"
        ) for button in form.find_all(["button", "input"], limit=100))
        if not (email and (applicant or resume) and submit and ("application-form" in markers or resume)):
            continue
        try:
            target = fixture_url(urljoin(page_url, str(form.get("action") or page_url)))
        except (ValueError, TypeError, AttributeError):
            continue
        if (urlsplit(target).hostname in employer_hosts and urlsplit(target).hostname == urlsplit(page_url).hostname
                and not _LOGIN.search(urlsplit(target).path)):
            return True
    return False


def _same_application_opening(data, identity, posting, target, employer_hosts):
    if not _same_posting(data, posting) or page_geography(data).scope_key != identity.geography:
        return False
    if identity.requisition_id and _requisition(data) != identity.requisition_id:
        return False
    if urlsplit(target).hostname != identity.host:
        return False
    if _specific_employer_url(target, employer_hosts) == identity.url:
        return True
    # A form may have its own job-specific endpoint, but generic forms do not
    # establish a path to this requisition.
    path = urlsplit(target).path.rstrip("/")
    base = urlsplit(identity.url).path.rstrip("/")
    return path in {f"{base}/apply", f"{base}/application"}


def _candidate_link(source_id, posting, start):
    if source_id == "himalayas":
        return posting.apply_url if posting.apply_url == posting.source_url else None
    if source_id == "remoteok" and posting.apply_url:
        try:
            if fixture_url(posting.apply_url) == fixture_url(start):
                return posting.apply_url
        except ValueError:
            return None
    return posting.source_url


def verify_remote_fixture(
    source_id: str, posting: RawJobPosting, *, now: datetime,
    listing: PageFixture | None = None, employer: PageFixture | None = None,
    application: PageFixture | None = None, employer_hosts: frozenset[str] = frozenset(),
) -> RemoteEvidence:
    """Evaluate supplied fixtures only. This function cannot perform HTTP requests."""
    source_hosts = SOURCE_HOSTS[source_id]
    employer_hosts = frozenset(host for host in employer_hosts if host not in NON_EMPLOYER_HOSTS)
    eligibility = assess_remote_india(source_id, posting)
    expires = expiry_at(posting.raw_metadata.get("expires_at"))

    def result(listing_status, listing_reason, application_status, application_reason, **kwargs):
        # Preserve the eligibility evidence but do not bind conflicting or
        # unproven geography to another source's employer opening.
        if eligibility["status"] != "eligible":
            kwargs.pop("identity", None)
        return RemoteEvidence(
            listing_status, listing_reason, application_status, application_reason,
            eligibility, expires_at=expires, **kwargs,
        )

    if expires is not None and now >= expires:
        return result("expired", "feed_expiry", "expired", "listing_expired")
    if (posting.raw_metadata.get("site") != source_id or (
            posting.raw_metadata.get("source_attribution"), posting.raw_metadata.get("apply_policy"),
    ) != SOURCE_LINK_POLICIES[source_id]):
        return result("unconfirmed", "invalid_source_link_policy", "unconfirmed", "listing_not_verified")
    if not _source_listing(source_id, posting):
        return result("unconfirmed", "invalid_source_listing", "unconfirmed", "listing_not_verified")
    page = _inspect(posting.source_url, listing, source_hosts)
    if page.status != "ok":
        status = page.status
        if status == "expired" and (not page.final_url or _route(page.final_url) != _route(posting.source_url)):
            status = "unconfirmed"
        return result(status, page.reason, "blocked" if status == "blocked" else
                      "expired" if status == "expired" else "unconfirmed", "listing_not_verified")
    if _route(page.final_url) != _route(posting.source_url):
        return result("unconfirmed", "listing_destination_mismatch", "unconfirmed", "listing_not_verified")
    data = _job_posting(page.doc)
    if not _same_posting(data, posting):
        return result("unconfirmed", "listing_identity_not_proven", "unconfirmed", "listing_not_verified")
    listing_expiry = expiry_at(data.get("validThrough"))
    if listing_expiry is not None and (expires is None or listing_expiry < expires):
        expires = listing_expiry
    eligibility = assess_remote_india(source_id, posting, listing_data=data)
    if expires is not None and now >= expires:
        return result("expired", "listing_expiry", "expired", "listing_expired")

    identity = None
    employer_data = {}
    employer_url = _specific_employer_url(data.get("sameAs"), employer_hosts)
    employer_page = _inspect(data["sameAs"], employer, employer_hosts) if employer_url else None
    if employer_page and employer_page.status == "blocked":
        return result("verified", "listing_identity_confirmed", "blocked", employer_page.reason,
                      destination_hosts=employer_page.hosts)
    if (employer_page and employer_page.status == "expired" and employer_page.final_url
            and _specific_employer_url(employer_page.final_url, employer_hosts) == employer_url):
        if employer_page.reason in {"http_410", "explicit_closure"}:
            return result("expired", "linked_employer_closed", "expired", "listing_expired")
        return result("verified", "listing_identity_confirmed", "expired", "linked_employer_unavailable")
    if (employer_page and employer_page.status == "ok"
            and _specific_employer_url(employer_page.final_url, employer_hosts) == employer_url):
        employer_data = _job_posting(employer_page.doc)
        identity = _employer_identity(employer_data, posting, employer_page.final_url, employer_hosts)
        if not _same_posting(employer_data, posting):
            employer_data = {}
    if employer_data:
        eligibility = assess_remote_india(source_id, posting, listing_data=data, employer_data=employer_data)
        employer_expiry = expiry_at(employer_data.get("validThrough")) if identity else None
        if employer_expiry is not None and (expires is None or employer_expiry < expires):
            expires = employer_expiry
        if expires is not None and now >= expires:
            return result("expired", "verified_employer_expiry", "expired", "listing_expired", identity=identity)

    links = _application_hrefs(page.doc, page.final_url)
    if len(links) > 1:
        return result("verified", "listing_identity_confirmed", "ambiguous", "multiple_apply_links", identity=identity)
    start = links[0] if links else posting.apply_url
    if not start:
        return result("verified", "listing_identity_confirmed", "missing", "no_apply_link", identity=identity)
    try:
        start_url = fixture_url(start)
    except (ValueError, TypeError, AttributeError):
        return result("verified", "listing_identity_confirmed", "ambiguous", "invalid_apply_url", identity=identity)
    if _LOGIN.search(urlsplit(start_url).path):
        return result("verified", "listing_identity_confirmed", "blocked", "account_gate", identity=identity)
    if urlsplit(start_url).hostname not in source_hosts | employer_hosts:
        return result("verified", "listing_identity_confirmed", "ambiguous", "unapproved_apply_host", identity=identity)
    if _route(start_url) == _route(posting.source_url):
        return result("verified", "listing_identity_confirmed", "provider_mediated", "provider_listing_or_fragment", identity=identity)
    if source_id == "remoteok" and posting.apply_url:
        try:
            if _route(posting.apply_url) != _route(posting.source_url) and fixture_url(posting.apply_url) != start_url:
                raise ValueError("Conflicting supplied URL.")
        except ValueError:
            return result("verified", "listing_identity_confirmed", "ambiguous", "supplied_apply_mismatch", identity=identity)

    # Reuse the employer fixture only when it is also the actual selected path.
    if application is None and employer_page and employer_page.final_url == start_url:
        application = employer
    applied = _inspect(start, application, source_hosts | employer_hosts)
    if applied.status != "ok":
        status = applied.status if applied.status in {"blocked", "temporarily_failed"} else "unconfirmed"
        if (applied.status == "expired" and applied.final_url
                and (_route(applied.final_url) == _route(start_url)
                     or (identity and _route(applied.final_url) == _route(identity.url)))):
            status = "expired"
        return result("verified", "listing_identity_confirmed", status, applied.reason, identity=identity,
                      destination_hosts=applied.hosts)
    if urlsplit(applied.final_url).hostname in source_hosts:
        return result("verified", "listing_identity_confirmed", "provider_mediated", "provider_destination",
                      identity=identity, destination_hosts=applied.hosts)

    application_data = _job_posting(applied.doc)
    if not identity:
        identity = _employer_identity(application_data, posting, applied.final_url, employer_hosts)
    if _same_posting(application_data, posting):
        eligibility = assess_remote_india(source_id, posting, listing_data=data, employer_data=employer_data,
                                          application_data=application_data)
    if not identity or not _same_application_opening(application_data, identity, posting, applied.final_url, employer_hosts):
        return result("verified", "listing_identity_confirmed", "ambiguous", "employer_opening_not_proven",
                      destination_hosts=applied.hosts)
    application_expiry = expiry_at(application_data.get("validThrough"))
    if application_expiry is not None and (expires is None or application_expiry < expires):
        expires = application_expiry
    if expires is not None and now >= expires:
        return result("expired", "verified_employer_expiry", "expired", "listing_expired", identity=identity)
    if not _has_application_form(applied.doc, applied.final_url, employer_hosts):
        return result("verified", "listing_identity_confirmed", "unconfirmed", "application_form_not_confirmed",
                      identity=identity, destination_hosts=applied.hosts)
    candidate = _candidate_link(source_id, posting, start)
    if candidate is None:
        return result("verified", "listing_identity_confirmed", "ambiguous", "provider_link_policy_mismatch",
                      identity=identity, destination_hosts=applied.hosts)
    return result(
        "verified", "listing_identity_confirmed", "verified", "job_specific_application_form_confirmed",
        identity=identity, candidate_url=candidate, application_target=applied.final_url,
        destination_hosts=applied.hosts,
    )

