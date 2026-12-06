"""Execution policy, SSRF validation, and blocker taxonomy (adapted from AIHawk apply.py)."""

from __future__ import annotations

import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Error as PlaywrightError, Playwright

from hirest_browser.upstream.aihawk.adapted.constants import BLOCKED_BY, WHY_NOT_SENT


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


def launch_chromium(playwright: Playwright) -> Browser:
    """Launch headless Chromium, falling back to existing local ms-playwright builds if needed."""
    try:
        return playwright.chromium.launch(headless=True)
    except PlaywrightError as exc:
        if "Executable doesn't exist" not in str(exc):
            raise
        cache_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
        if cache_dir.exists():
            patterns = (
                "chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe",
                "chromium-*/chrome-win64/chrome.exe",
                "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
                "chromium-*/chrome-linux/chrome",
            )
            for pattern in patterns:
                matches = sorted(cache_dir.glob(pattern), reverse=True)
                if matches:
                    return playwright.chromium.launch(headless=True, executable_path=str(matches[0]))
        raise
