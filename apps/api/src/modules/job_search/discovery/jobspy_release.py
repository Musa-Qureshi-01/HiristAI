"""Assess trusted release evidence without granting live JobSpy admission."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

from ..providers.jobspy_provider import PILOT_BOARDS, PilotBoard

Evidence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)]


class BoardAuthorization(BaseModel):
    """A record supplied by a trusted operator, never by a board or job listing."""

    model_config = ConfigDict(extra="forbid")
    board: PilotBoard
    configuration_version: int = Field(ge=1, strict=True)
    authorization_ref: Evidence
    access_method: Evidence
    operator: Evidence
    cadence_minutes: int = Field(ge=1, strict=True)
    requests_per_minute: int = Field(ge=1, strict=True)
    permitted_fields: list[Evidence] = Field(min_length=1, max_length=32)
    permitted_uses: list[Evidence] = Field(min_length=1, max_length=16)
    observation_start: AwareDatetime
    observation_end: AwareDatetime
    review_or_expires_at: AwareDatetime
    sampling_method: Evidence
    rollback_procedure: Evidence


class BoardReadiness(BaseModel):
    model_config = ConfigDict(extra="forbid")
    board: PilotBoard
    configuration_version: int = Field(ge=1, strict=True)
    approved_transport_ref: Evidence
    packaged_worker_ref: Evidence
    scheduler_owner: Evidence
    rollback_rehearsal_ref: Evidence


@dataclass(frozen=True)
class BoardReleaseDecision:
    board: PilotBoard
    ready_for_review: bool
    blockers: tuple[str, ...]
    live_enabled: Literal[False] = False


def assess_board_release(
    board: PilotBoard, *, configuration_version: int, now: datetime,
    authorization: dict | None, readiness: dict | None,
) -> BoardReleaseDecision:
    """Check prerequisites for a separate release review. No result can enable a board."""
    if board not in PILOT_BOARDS or now.utcoffset() is None:
        raise ValueError("A supported board and timezone-aware time are required.")
    blockers = []
    try:
        auth = BoardAuthorization.model_validate(authorization)
    except ValidationError:
        blockers.append("authorization_missing_or_incomplete")
    else:
        if (auth.board, auth.configuration_version) != (board, configuration_version):
            blockers.append("authorization_scope_mismatch")
        if now >= auth.review_or_expires_at:
            blockers.append("authorization_expired")
        if not auth.observation_start <= now < auth.observation_end <= auth.review_or_expires_at:
            blockers.append("observation_window_invalid_or_inactive")
    try:
        checks = BoardReadiness.model_validate(readiness)
    except ValidationError:
        blockers.append("readiness_missing_or_incomplete")
    else:
        if (checks.board, checks.configuration_version) != (board, configuration_version):
            blockers.append("readiness_scope_mismatch")

    return BoardReleaseDecision(board, not blockers, tuple(blockers))
