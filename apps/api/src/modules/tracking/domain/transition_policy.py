"""Recruitment lifecycle stages and transition policy (distinct from TASK-08 execution states)."""

from __future__ import annotations

from fastapi import HTTPException

RECRUITMENT_STAGES = (
    "APPLIED",
    "UNDER_REVIEW",
    "SHORTLISTED",
    "ASSESSMENT",
    "INTERVIEW",
    "OFFER",
    "ACCEPTED",
    "DECLINED",
    "REJECTED",
    "WITHDRAWN",
    "CLOSED",
)

TERMINAL_CANDIDATE_STAGES = {"ACCEPTED", "DECLINED", "WITHDRAWN"}

RESPONSE_CATEGORY_TO_STAGE: dict[str, str] = {
    "status_update": "UNDER_REVIEW",
    "shortlisted": "SHORTLISTED",
    "assessment": "ASSESSMENT",
    "interview_invite": "INTERVIEW",
    "interview_reschedule": "INTERVIEW",
    "offer": "OFFER",
    "rejection": "REJECTED",
    "withdrawn": "CLOSED",
}


def can_auto_transition(current_stage: str, proposed_stage: str) -> tuple[bool, str]:
    """Check whether an automated employer response may update outcome_stage."""
    if proposed_stage not in RECRUITMENT_STAGES:
        return False, f"Unknown stage {proposed_stage}."
    if current_stage in TERMINAL_CANDIDATE_STAGES:
        return False, f"Terminal candidate outcome {current_stage} is protected from automated overwrite."
    if current_stage == proposed_stage:
        return False, "Already in proposed stage."
    return True, ""


def assert_candidate_transition(current_stage: str, next_stage: str) -> None:
    """Validate candidate-initiated recruitment stage transition."""
    if next_stage not in RECRUITMENT_STAGES:
        raise HTTPException(422, f"Invalid recruitment stage '{next_stage}'.")
    if current_stage == next_stage:
        return
