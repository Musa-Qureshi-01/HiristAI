"""slowapi rate limiter setup."""
from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

# Default rate limiter — keyed on client IP
limiter = Limiter(key_func=get_remote_address, default_limits=["100/minute"])
