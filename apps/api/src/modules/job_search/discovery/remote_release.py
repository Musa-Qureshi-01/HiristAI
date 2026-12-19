"""Review-only release prerequisites for the isolated remote-feed pilot."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

RemoteSourceId = Literal["himalayas", "jobicy", "remoteok", "weworkremotely"]
EvidenceRef = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)]


class RemotePilotFlags(BaseModel):
    offline_pilot_requested: bool = False
    live_collection_requested: bool = False
    live_publication_requested: bool = False

    @property
    def offline_admitted(self):
        return self.offline_pilot_requested and not self.live_collection_requested and not self.live_publication_requested


def pilot_flags() -> RemotePilotFlags:
    def requested(name):
        return os.environ.get(name, "").strip().lower() == "true"

    return RemotePilotFlags(
        offline_pilot_requested=requested("REMOTE_FEED_OFFLINE_PILOT_ENABLED"),
        live_collection_requested=requested("REMOTE_FEED_COLLECTION_ENABLED"),
        live_publication_requested=requested("REMOTE_FEED_PUBLICATION_ENABLED"),
    )


class RemoteReleaseEvidence(BaseModel):
    """Operator-held evidence for release review, never fixture task input."""

    model_config = ConfigDict(extra="forbid")

    source_id: RemoteSourceId
    configuration_version: int = Field(ge=1, strict=True)
    operator: Annotated[str, StringConstraints(pattern=r"^user_[A-Za-z0-9]+$", max_length=128)]
    authorization_reference: EvidenceRef
    target_environment: EvidenceRef
    permitted_fields: list[EvidenceRef] = Field(min_length=1, max_length=32)
    attribution_reference: EvidenceRef
    application_policy_reference: EvidenceRef
    transport_review_reference: EvidenceRef
    worker_artifact_reference: EvidenceRef
    applied_migration_reference: EvidenceRef
    scheduler_owner: EvidenceRef
    rollback_rehearsal_reference: EvidenceRef
    deduplication_reference: EvidenceRef
    live_verification_reference: EvidenceRef
    proof_kind: Literal["authorized_live_probe"]
    cadence_minutes: int = Field(ge=1, strict=True)
    observed_listings: int = Field(ge=1, strict=True)
    verified_application_paths: int = Field(ge=1, strict=True)
    verified_at: AwareDatetime
    review_expires_at: AwareDatetime


class RemoteReleaseDecision(BaseModel):
    source_id: RemoteSourceId
    ready_for_review: bool
    blockers: list[str]
    live_collection_enabled: Literal[False] = False
    live_publication_enabled: Literal[False] = False


def assess_remote_release(
    source_id: RemoteSourceId, *, configuration_version: int | None,
    min_poll_minutes: int | None, permission_metadata: dict | None, now: datetime | None = None,
) -> RemoteReleaseDecision:
    """Check completeness of trusted stored evidence; never grants activation."""
    now = now or datetime.now(UTC)
    metadata = permission_metadata or {}
    blockers = []
    if metadata.get("approved_use") != "live_release_review":
        blockers.append("live_authorization_not_recorded")
    try:
        evidence = RemoteReleaseEvidence.model_validate(metadata.get("release_evidence"))
    except ValidationError:
        blockers.append("production_readiness_evidence_missing")
    else:
        if evidence.source_id != source_id or evidence.configuration_version != configuration_version:
            blockers.append("release_scope_mismatch")
        if min_poll_minutes is None or evidence.cadence_minutes < min_poll_minutes:
            blockers.append("polling_cadence_not_approved")
        if evidence.verified_application_paths > evidence.observed_listings:
            blockers.append("inconsistent_live_verification_counts")
        if not now - timedelta(hours=24) <= evidence.verified_at <= now < evidence.review_expires_at:
            blockers.append("live_verification_or_review_stale")
    # Even a complete record is a proposal for separate release approval.
    return RemoteReleaseDecision(source_id=source_id, ready_for_review=not blockers, blockers=blockers)

