"""Security guardrails: SSRF prevention, bounded HTTP fetching, and HTML sanitization."""

from __future__ import annotations

import html
import ipaddress
import re
import socket
from functools import lru_cache
from urllib.parse import urljoin, urlparse

import httpx

MAX_RESPONSE_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_REDIRECTS = 3

_METADATA_HOSTS = {
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
    "100.100.100.200",
}

_SCRIPT_STYLE_RE = re.compile(r"<(script|style|iframe|object|embed)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"[ \t\r\f\v]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


class UnsafeUrlError(ValueError):
    """Raised when an outbound URL violates SSRF or scheme policies."""


def _is_blocked_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


@lru_cache(maxsize=512)
def _resolve_host_ips(host: str, port: int) -> tuple[str, ...]:
    try:
        infos = socket.getaddrinfo(host, port)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"DNS resolution failed for {host}: {exc}") from exc
    return tuple(info[4][0].split("%")[0] for info in infos)


def validate_outbound_url(url: str) -> str:
    """Validate scheme, reject credentials/metadata/private IPs, and return normalized URL."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeUrlError(f"Unsupported URL scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise UnsafeUrlError("URL must include a hostname.")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing embedded credentials are not allowed.")

    host = parsed.hostname.lower().rstrip(".")
    if host in _METADATA_HOSTS or host in {"localhost", "localhost.localdomain"}:
        raise UnsafeUrlError(f"Blocked internal/metadata host: {host}")

    # Direct IP literal check first, then cached DNS resolution check.
    try:
        if _is_blocked_ip(host):
            raise UnsafeUrlError(f"Blocked non-public IP address: {host}")
    except ValueError:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        for resolved_ip in _resolve_host_ips(host, port):
            if _is_blocked_ip(resolved_ip):
                raise UnsafeUrlError(f"Host {host} resolves to blocked IP {resolved_ip}")

    return parsed.geturl()


def safe_http_get(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_RESPONSE_BYTES,
    client: httpx.Client | None = None,
) -> httpx.Response:
    """Perform an SSRF-checked GET with manual redirect validation and response size cap."""
    current_url = validate_outbound_url(url)
    owns_client = client is None
    http = client or httpx.Client(timeout=timeout, follow_redirects=False)
    try:
        for _ in range(MAX_REDIRECTS + 1):
            response = http.get(
                current_url,
                headers={"User-Agent": "HiristAI-Discovery/1.0 (+https://hiristai.com)"},
            )
            if response.is_redirect and "location" in response.headers:
                current_url = validate_outbound_url(
                    urljoin(current_url, response.headers["location"])
                )
                continue
            if len(response.content) > max_bytes:
                raise ValueError(f"Response exceeded {max_bytes} bytes limit.")
            return response
        raise UnsafeUrlError("Too many HTTP redirects.")
    finally:
        if owns_client:
            http.close()


def sanitize_external_html(raw_html: str) -> str:
    """Strip unsafe HTML/scripts and return clean, XSS-safe plain text."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", unescaped)
    with_breaks = re.sub(r"(?i)<(br|p|div|li|h[1-6]|tr)[^>]*>", "\n", no_scripts)
    plain = _TAG_RE.sub(" ", with_breaks)
    lines = [_WHITESPACE_RE.sub(" ", line).strip() for line in plain.splitlines()]
    joined = "\n".join(line for line in lines if line)
    return _NEWLINES_RE.sub("\n\n", joined).strip()
