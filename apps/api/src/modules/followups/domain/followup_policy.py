"""Follow-up eligibility and suppression policies (TASK-09C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

SUPPRESSED_STAGES = frozenset({"REJECTED", "WITHDRAWN", "DECLINED", "CLOSED", "ACCEPTED"})


def is_followup_suppressed(*, outcome_stage: str, is_uncertain_submission: bool) -> tuple[bool, str]:
    if is_uncertain_submission:
        return True, "Submission status is uncertain; confirm submission before following up."
    if outcome_stage in SUPPRESSED_STAGES:
        return True, f"Suppressed because outcome is {outcome_stage}."
    return False, ""


def compute_followup_due_at(
    *,
    applied_at: datetime,
    last_activity_at: datetime,
    default_followup_days: int = 7,
) -> datetime:
    ref = max(applied_at, last_activity_at)
    ref_utc = ref if ref.tzinfo else ref.replace(tzinfo=UTC)
    return ref_utc + timedelta(days=max(1, default_followup_days))
