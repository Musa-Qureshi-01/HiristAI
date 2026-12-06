"""Explainable, evidence-based ghost-job risk signals (never definitive accusations)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def compute_ghost_risk_signals(
    *,
    posted_at: datetime | None,
    first_seen_at: datetime | None,
    last_verified_at: datetime | None,
    description_text: str,
    repost_count: int = 0,
    now: datetime | None = None,
) -> tuple[float, list[dict[str, str | float]]]:
    """Return (risk_score [0..1], list of explainable risk signals)."""
    ref = _ensure_utc(now) or datetime.now(UTC)
    signals: list[dict[str, str | float]] = []

    posted_utc = _ensure_utc(posted_at)
    if posted_utc and (ref - posted_utc) > timedelta(days=45):
        days = (ref - posted_utc).days
        signals.append(
            {
                "code": "stale_posting_age",
                "weight": 0.35,
                "explanation": f"Original posting date is {days} days old (> 45 days).",
            }
        )

    first_utc = _ensure_utc(first_seen_at)
    verified_utc = _ensure_utc(last_verified_at)
    if first_utc and (ref - first_utc) > timedelta(days=30) and verified_utc is None:
        signals.append(
            {
                "code": "unverified_long_open",
                "weight": 0.25,
                "explanation": "Seen for over 30 days without a recent availability verification.",
            }
        )

    if len(description_text.strip()) < 120:
        signals.append(
            {
                "code": "sparse_description",
                "weight": 0.2,
                "explanation": "Job description is unusually brief (< 120 characters).",
            }
        )

    if repost_count >= 2:
        signals.append(
            {
                "code": "repeated_reposting",
                "weight": 0.25,
                "explanation": f"Similar role fingerprint observed {repost_count} times across sources.",
            }
        )

    score = min(1.0, round(sum(float(s["weight"]) for s in signals), 2))
    return score, signals
