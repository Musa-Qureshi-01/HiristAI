"""Safe email HTML sanitization, link extraction, and early recruitment relevance filter."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

import bleach
from bs4 import BeautifulSoup

from .contracts import NormalizedMessage

_ALLOWED_TAGS = ["p", "br", "div", "span", "strong", "b", "em", "i", "ul", "ol", "li", "a", "blockquote"]
_ALLOWED_ATTRS = {"a": ["href", "title"]}

_URL_RE = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)

_ATS_DOMAINS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "myworkdayjobs.com",
    "workday.com",
    "smartrecruiters.com",
    "icims.com",
    "jobvite.com",
    "bamboohr.com",
    "hackerrank.com",
    "codility.com",
    "codesignal.com",
    "calendly.com",
)

_RECRUITMENT_TERMS = (
    "application",
    "interview",
    "recruiter",
    "talent acquisition",
    "hiring",
    "shortlist",
    "assessment",
    "coding challenge",
    "offer",
    "thank you for applying",
    "requisition",
    "next steps",
    "position",
    "candidate",
)


def is_safe_external_url(url: str) -> bool:
    """Block javascript:, data:, credentials, loopback, and private/metadata IPs."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    if parts.username or parts.password:
        return False
    host = parts.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1", "169.254.169.254", "metadata.google.internal"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def sanitize_email_html(raw_html: str) -> str:
    """Strip scripts, styles, tracking pixels, and unsafe links from untrusted email HTML."""
    if not raw_html.strip():
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "iframe", "object", "embed", "form", "img"]):
        tag.decompose()
    cleaned = bleach.clean(
        str(soup),
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        protocols=["http", "https", "mailto"],
        strip=True,
    )
    return cleaned[:24_000]


def extract_safe_links(raw_html: str, body_text: str) -> list[str]:
    """Extract deduplicated safe HTTP/HTTPS links from email HTML and plain text."""
    candidates: list[str] = []
    if raw_html:
        soup = BeautifulSoup(raw_html, "html.parser")
        for a in soup.find_all("a", href=True):
            candidates.append(str(a["href"]).strip())
    if body_text:
        candidates.extend(_URL_RE.findall(body_text))

    seen: set[str] = set()
    out: list[str] = []
    for link in candidates:
        clean = link.rstrip(".,;:")
        if clean not in seen and is_safe_external_url(clean):
            seen.add(clean)
            out.append(clean)
        if len(out) >= 20:
            break
    return out


def is_recruitment_relevant(msg: NormalizedMessage, known_app_domains: set[str] | None = None) -> bool:
    """Early relevance filter to avoid storing unrelated mailbox correspondence."""
    domain = msg.sender_domain.lower()
    if any(ats in domain for ats in _ATS_DOMAINS):
        return True
    if known_app_domains and domain in known_app_domains:
        return True
    haystack = f"{msg.subject} {msg.snippet} {msg.body_text[:1500]}".lower()
    if any(term in haystack for term in _RECRUITMENT_TERMS):
        return True
    return False

