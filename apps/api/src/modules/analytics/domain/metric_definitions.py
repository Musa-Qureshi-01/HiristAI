"""Versioned analytics metric definitions, cohort rules & CSV safety (TASK-09D)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

METRIC_DEFINITION_VERSION = "v1"
MIN_SAMPLE_SIZE = 3

VERIFIED_EXCLUDED_APP_STATUSES = frozenset(
    {"DRAFT", "CANCELLED", "PREPARING", "READY_FOR_REVIEW", "APPROVED", "SUBMISSION_UNCERTAIN"}
)
SUBSTANTIVE_RESPONSE_CATEGORIES = frozenset(
    {"interview_invite", "assessment_invite", "offer", "rejection", "under_review", "recruiter_outreach"}
)


def resolve_window(
    window: str,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> tuple[datetime | None, datetime, str]:
    now = datetime.now(UTC)
    end = (end_date if end_date and end_date.tzinfo else end_date.replace(tzinfo=UTC)) if end_date else now
    w = (window or "30d").lower()
    if w == "custom" and start_date is not None:
        start = start_date if start_date.tzinfo else start_date.replace(tzinfo=UTC)
        return start, end, f"{start.date().isoformat()} to {end.date().isoformat()}"
    if w == "7d":
        return end - timedelta(days=7), end, "Last 7 days"
    if w == "90d":
        return end - timedelta(days=90), end, "Last 90 days"
    if w == "all":
        return None, end, "All time"
    return end - timedelta(days=30), end, "Last 30 days"


def safe_rate(numerator: int, denominator: int, *, min_sample: int = 1) -> tuple[float | None, bool]:
    """Return (percentage_0_to_100, insufficient_data) with zero-denominator safety."""
    if denominator <= 0 or denominator < min_sample:
        return None, True
    return round((numerator / denominator) * 100.0, 1), False


def safe_csv_cell(value: object) -> str:
    """Prevent CSV formula injection (=, +, -, @, tab, CR) in exported cells."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text
