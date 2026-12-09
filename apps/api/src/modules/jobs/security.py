"""Compatibility exports for the shared Job Search outbound policy."""

from src.modules.job_search.security import (
    DEFAULT_TIMEOUT_SECONDS,
    MAX_REDIRECTS,
    MAX_RESPONSE_BYTES,
    UnsafeUrlError,
    safe_http_get,
    sanitize_external_html,
    validate_outbound_url,
)

__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_REDIRECTS",
    "MAX_RESPONSE_BYTES",
    "UnsafeUrlError",
    "safe_http_get",
    "sanitize_external_html",
    "validate_outbound_url",
]
