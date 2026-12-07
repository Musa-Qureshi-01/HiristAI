"""Notification preference, quiet-hours, and safe deep-link policies (TASK-09C)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ESSENTIAL_CATEGORIES = frozenset({"SECURITY", "ACCOUNT"})

ALL_CATEGORIES = (
    "JOB_ALERT",
    "RECOMMENDATION",
    "APPLICATION",
    "EMPLOYER_RESPONSE",
    "INTERVIEW",
    "ASSESSMENT",
    "FOLLOW_UP",
    "DOCUMENT",
    "INTEGRATION",
    "ACCOUNT",
    "SECURITY",
)


def validate_safe_action_url(url: str | None) -> str:
    """Allow only internal relative paths starting with a single '/'."""
    if not url:
        return ""
    cleaned = url.strip()
    if not cleaned.startswith("/") or cleaned.startswith("//"):
        return ""
    lowered = cleaned.lower()
    if "javascript:" in lowered or "data:" in lowered:
        return ""
    return cleaned[:512]


def safe_zone(tz_name: str | None) -> ZoneInfo:
    if not tz_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def _parse_hhmm(val: str, fallback: time) -> time:
    try:
        hh, mm = val.strip().split(":", 1)
        return time(hour=max(0, min(23, int(hh))), minute=max(0, min(59, int(mm))))
    except (ValueError, TypeError):
        return fallback


def is_in_quiet_hours(
    *,
    now_utc: datetime,
    timezone_name: str,
    quiet_enabled: bool,
    quiet_start_local: str,
    quiet_end_local: str,
) -> bool:
    if not quiet_enabled:
        return False
    local_dt = now_utc.astimezone(safe_zone(timezone_name))
    cur = local_dt.time()
    start_t = _parse_hhmm(quiet_start_local, time(22, 0))
    end_t = _parse_hhmm(quiet_end_local, time(8, 0))
    if start_t <= end_t:
        return start_t <= cur < end_t
    return cur >= start_t or cur < end_t


def next_quiet_end_utc(
    *,
    now_utc: datetime,
    timezone_name: str,
    quiet_end_local: str,
) -> datetime:
    tz = safe_zone(timezone_name)
    local_dt = now_utc.astimezone(tz)
    end_t = _parse_hhmm(quiet_end_local, time(8, 0))
    candidate = local_dt.replace(hour=end_t.hour, minute=end_t.minute, second=0, microsecond=0)
    if candidate <= local_dt:
        candidate = candidate + timedelta(days=1)
    return candidate.astimezone(ZoneInfo("UTC"))


def is_channel_enabled_for_category(
    *,
    category: str,
    channel: str,
    priority: str,
    email_enabled: bool,
    category_settings: dict | None,
) -> bool:
    """Evaluate whether a channel is enabled for a category; essential categories bypass muting."""
    if category in ESSENTIAL_CATEGORIES:
        return True if channel == "in_app" else email_enabled
    if channel == "email" and not email_enabled:
        return False
    cfg = (category_settings or {}).get(category)
    if isinstance(cfg, dict) and channel in cfg:
        return bool(cfg[channel])
    return not (channel == "email" and priority == "low")
