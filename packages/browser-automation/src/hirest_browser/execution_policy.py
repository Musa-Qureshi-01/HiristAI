"""Execution policy, SSRF validation, and blocker taxonomy (adapted from AIHawk apply.py)."""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlsplit

# Blocker taxonomy adapted from AIHawk src/aihawk/apply.py
BLOCKED_BY = ("captcha", "login", "closed", "broken_page", "missing_info", "unsupported", "other")

WHY_NOT_SENT = {
    "captcha": "A CAPTCHA or anti-bot gate requires candidate action.",
    "login": "The employer site requires candidate sign-in or MFA.",
    "closed": "The job posting is closed or no longer accepting applications.",
    "broken_page": "The employer application page failed to load cleanly.",
    "missing_info": "Required application fields or screening answers are missing.",
    "unsupported": "The employer form is not supported for automated submission.",
    "refused_by_form": "The employer form rejected one or more field values.",
    "never_clicked": "The submit control did not respond.",
    "dry_run": "Dry-run mode: no submission was transmitted.",
    "other": "The application form could not be completed automatically.",
}


class BrowserSafetyError(ValueError):
    """Raised when a target URL violates SSRF or destination policy."""


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_destination_url(url: str, *, allow_localhost_test: bool | None = None) -> str:
    """Validate destination URL against SSRF, credentials, and private network rules."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise BrowserSafetyError("Only HTTP/HTTPS destination URLs with a valid host are allowed.")
    if parts.username or parts.password:
        raise BrowserSafetyError("Embedded URL credentials are forbidden.")

    if allow_localhost_test is None:
        allow_localhost_test = os.getenv("HIREST_ALLOW_LOCALHOST_TEST_FORMS") == "1"

    host = parts.hostname.lower()
    if host in ("169.254.169.254", "metadata.google.internal"):
        raise BrowserSafetyError("Cloud metadata endpoints are forbidden.")
    if host in ("localhost", "127.0.0.1", "::1"):
        if allow_localhost_test:
            return url
        raise BrowserSafetyError("Loopback destinations are forbidden outside test harness.")

    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise BrowserSafetyError(f"Destination host could not be resolved: {host}") from exc

    for info in infos:
        ip_addr = info[4][0]
        if _is_forbidden_ip(ip_addr) and not allow_localhost_test:
            raise BrowserSafetyError(f"Destination resolves to a non-public IP address: {ip_addr}")
    return url


def classify_ats_platform(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    if "greenhouse.io" in host:
        return "greenhouse"
    if "lever.co" in host:
        return "lever"
    if "ashbyhq.com" in host:
        return "ashby"
    if "workday" in host or "myworkdayjobs" in host:
        return "workday"
    return "generic"
