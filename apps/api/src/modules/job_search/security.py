"""Security guardrails: SSRF prevention, bounded HTTP fetching, and HTML sanitization."""

from __future__ import annotations

import asyncio
import html
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
from time import monotonic

import httpx

MAX_RESPONSE_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_REDIRECTS = 3
_FETCH_SLOTS = BoundedSemaphore(8)
_DNS_SLOTS = BoundedSemaphore(8)
_DNS = ThreadPoolExecutor(max_workers=8, thread_name_prefix="job-search-dns")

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
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not ip.is_global or ip.is_multicast or ip.is_reserved


def _resolve_host_ips(host: str, port: int) -> tuple[str, ...]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeUrlError("Destination could not be resolved.") from exc
    return tuple(dict.fromkeys(info[4][0] for info in infos))


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError("Job Search fetch deadline exceeded.")
    return remaining


def _validated_destination(
    url: str, deadline: float, allowed_hosts: frozenset[str] | None = None,
    *, offline_fixture: bool = False,
) -> tuple[httpx.URL, tuple[str, ...]]:
    if any(ord(char) < 32 or ord(char) == 127 for char in url):
        raise UnsafeUrlError("Invalid characters in destination URL.")
    try:
        parsed = httpx.URL(url.strip())
    except (httpx.InvalidURL, ValueError) as exc:
        raise UnsafeUrlError("Invalid destination URL.") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.host or parsed.userinfo:
        raise UnsafeUrlError("Destination must be an HTTP(S) URL without credentials.")

    host = parsed.raw_host.decode("ascii").lower().rstrip(".")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if allowed_hosts is not None and (
        parsed.scheme != "https" or parsed.port not in (None, 443) or host not in allowed_hosts
    ):
        raise UnsafeUrlError("Destination is outside the approved HTTPS hosts.")
    if host in _METADATA_HOSTS or host in {"localhost", "localhost.localdomain"}:
        raise UnsafeUrlError("Internal destination is blocked.")

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        if offline_fixture:
            # Only safe_http_get_fixture supplies this flag, with a locally
            # constructed MockTransport. No DNS lookup or socket is possible.
            return parsed, ("93.184.216.34",)
        if not _DNS_SLOTS.acquire(blocking=False):
            raise UnsafeUrlError("Destination resolver is at capacity.")
        try:
            result = _DNS.submit(_resolve_host_ips, host, port)
        except BaseException:
            _DNS_SLOTS.release()
            raise
        result.add_done_callback(lambda _: _DNS_SLOTS.release())
        try:
            addresses = result.result(timeout=_remaining(deadline))
        except TimeoutError as exc:
            result.cancel()
            raise UnsafeUrlError("Destination resolution timed out.") from exc
    else:
        addresses = (str(literal),)

    if not addresses or any("%" in ip or _is_blocked_ip(ip) for ip in addresses):
        raise UnsafeUrlError("Non-public destination is blocked.")
    return parsed, addresses


def validate_outbound_url(url: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> str:
    """Validate a submitted URL. Fetching always validates again at connection time."""
    return str(_validated_destination(url, monotonic() + timeout)[0])


@asynccontextmanager
async def _stream(
    logical: httpx.URL, ip: str, timeout: float, client: httpx.Client | None
):
    # Connect to the vetted IP. Keep the original HTTP authority and TLS identity.
    target = logical.copy_with(host=ip)
    hostname = logical.raw_host.decode("ascii")
    headers = {
        "Host": logical.netloc.decode("ascii"),
        "User-Agent": "HiristAI-Discovery/1.0 (+https://hiristai.com)",
        "Accept-Encoding": "identity",
    }
    options = {
        "headers": headers,
        "extensions": {"sni_hostname": hostname},
        "timeout": timeout,
        "follow_redirects": False,
    }
    if client is not None:
        # In-process mock clients used by provider and availability fixtures.
        with client.stream("GET", target, **options) as response:
            yield response
        return
    # A fresh connection per hop prevents cross-origin pool reuse and cookie sharing.
    async with (
        httpx.AsyncClient(trust_env=False) as http,
        http.stream("GET", target, **options) as response,
    ):
        yield response


async def _read_body(response: httpx.Response, max_bytes: int, deadline: float) -> bytes:
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise ValueError("Unexpected response content encoding.")
    length = response.headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > max_bytes):
        raise ValueError("Invalid or oversized response length.")
    if response.is_stream_consumed:
        if len(response.content) > max_bytes:
            raise ValueError("Response exceeded size limit.")
        return response.content
    body = bytearray()
    if isinstance(response.stream, httpx.AsyncByteStream):
        async for chunk in response.aiter_raw(chunk_size=65536):
            _remaining(deadline)
            if len(body) + len(chunk) > max_bytes:
                raise ValueError("Response exceeded size limit.")
            body.extend(chunk)
    else:
        for chunk in response.iter_raw(chunk_size=65536):
            _remaining(deadline)
            if len(body) + len(chunk) > max_bytes:
                raise ValueError("Response exceeded size limit.")
            body.extend(chunk)
    return bytes(body)


async def _fetch(
    url: str, deadline: float, max_bytes: int, client: httpx.Client | None,
    allowed_hosts: frozenset[str] | None,
    before_request=None, *, offline_fixture: bool = False,
):
    async with asyncio.timeout(_remaining(deadline)):
        for _ in range(MAX_REDIRECTS + 1):
            logical, addresses = _validated_destination(url, deadline, allowed_hosts, offline_fixture=offline_fixture)
            for index, address in enumerate(addresses):
                try:
                    if before_request is not None:
                        await before_request()
                    async with _stream(logical, address, _remaining(deadline), client) as response:
                        if response.is_redirect and "location" in response.headers:
                            try:
                                url = str(logical.join(response.headers["location"]))
                            except (httpx.InvalidURL, ValueError) as exc:
                                raise UnsafeUrlError("Invalid redirect destination.") from exc
                            break
                        content = await _read_body(response, max_bytes, deadline)
                        _remaining(deadline)
                        return httpx.Response(
                            response.status_code,
                            headers=response.headers,
                            content=content,
                            request=httpx.Request("GET", logical),
                        )
                except httpx.ConnectError:
                    if index == len(addresses) - 1:
                        raise
                except httpx.InvalidURL as exc:
                    raise UnsafeUrlError("Invalid redirect or destination URL.") from exc
        raise UnsafeUrlError("Too many HTTP redirects.")


def safe_http_get(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_RESPONSE_BYTES,
    client: httpx.Client | None = None,
    allowed_hosts: frozenset[str] | None = None,
    before_request=None,
) -> httpx.Response:
    """Fetch with a pinned destination, shared deadline and bounded streaming."""
    if not 0 < timeout <= DEFAULT_TIMEOUT_SECONDS or not 0 < max_bytes <= MAX_RESPONSE_BYTES:
        raise ValueError("Invalid Job Search fetch limits.")
    if not _FETCH_SLOTS.acquire(blocking=False):
        raise UnsafeUrlError("Job Search fetch concurrency limit reached.")
    try:
        return asyncio.run(_fetch(url, monotonic() + timeout, max_bytes, client, allowed_hosts, before_request))
    finally:
        _FETCH_SLOTS.release()


def safe_http_get_fixture(
    url: str, *, fixture_transport: httpx.MockTransport, allowed_hosts: frozenset[str],
    timeout: float = DEFAULT_TIMEOUT_SECONDS, max_bytes: int = MAX_RESPONSE_BYTES,
) -> httpx.Response:
    """Exercise bounded redirect/body validation without DNS or network access."""
    if not isinstance(fixture_transport, httpx.MockTransport) or not allowed_hosts:
        raise TypeError("An explicit offline fixture transport and host allowlist are required.")
    if not 0 < timeout <= DEFAULT_TIMEOUT_SECONDS or not 0 < max_bytes <= MAX_RESPONSE_BYTES:
        raise ValueError("Invalid Job Search fetch limits.")
    if not _FETCH_SLOTS.acquire(blocking=False):
        raise UnsafeUrlError("Job Search fetch concurrency limit reached.")
    try:
        with httpx.Client(transport=fixture_transport, trust_env=False) as client:
            return asyncio.run(_fetch(
                url, monotonic() + timeout, max_bytes, client, allowed_hosts, offline_fixture=True,
            ))
    finally:
        _FETCH_SLOTS.release()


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
