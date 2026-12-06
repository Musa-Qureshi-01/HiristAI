"""Deterministic application lifecycle state machine."""

from __future__ import annotations

from fastapi import HTTPException

VALID_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"PREPARING", "CANCELLED"},
    "PREPARING": {"NEEDS_INPUT", "AWAITING_APPROVAL", "MANUAL_ACTION_REQUIRED", "FAILED", "CANCELLED"},
    "NEEDS_INPUT": {"AWAITING_APPROVAL", "PREPARING", "MANUAL_ACTION_REQUIRED", "CANCELLED"},
    "AWAITING_APPROVAL": {"APPROVED", "NEEDS_INPUT", "EXPIRED", "CANCELLED"},
    "APPROVED": {"SUBMITTING", "AWAITING_APPROVAL", "NEEDS_INPUT", "EXPIRED", "CANCELLED"},
    "SUBMITTING": {"SUBMITTED", "SUBMISSION_UNCERTAIN", "MANUAL_ACTION_REQUIRED", "FAILED"},
    "FAILED": {"PREPARING", "MANUAL_ACTION_REQUIRED", "CANCELLED"},
    "SUBMISSION_UNCERTAIN": {"SUBMITTED", "FAILED", "MANUAL_ACTION_REQUIRED"},
    "MANUAL_ACTION_REQUIRED": {"PREPARING", "SUBMITTED", "CANCELLED"},
    "SUBMITTED": set(),
    "CANCELLED": set(),
    "EXPIRED": {"PREPARING", "CANCELLED"},
}


def assert_valid_transition(current_status: str, next_status: str) -> None:
    allowed = VALID_TRANSITIONS.get(current_status, set())
    if next_status not in allowed:
        raise HTTPException(
            409,
            f"Invalid application transition from {current_status} to {next_status}.",
        )
