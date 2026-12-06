"""Immutable approval hashing & validation policy."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from hiristai_database.application_models import ApplicationApproval

APPROVAL_TTL_HOURS = 24


def compute_approval_hash(
    *,
    profile_id: UUID,
    job_id: UUID,
    destination_url: str,
    form_schema_hash: str,
    field_values: dict[str, Any],
    answers: dict[str, str],
    artifact_hashes: list[str],
) -> str:
    payload = {
        "profile_id": str(profile_id),
        "job_id": str(job_id),
        "destination_url": destination_url,
        "form_schema_hash": form_schema_hash,
        "field_values": field_values,
        "answers": answers,
        "artifact_hashes": sorted(artifact_hashes),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def is_approval_valid(
    approval: ApplicationApproval | None,
    *,
    expected_hash: str,
    now: datetime | None = None,
) -> bool:
    if approval is None:
        return False
    if approval.revoked_at is not None:
        return False
    if not approval.declarations_accepted:
        return False
    cur = now or datetime.now(UTC)
    exp = approval.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= cur:
        return False
    return approval.approval_hash == expected_hash


def default_approval_expiry(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)) + timedelta(hours=APPROVAL_TTL_HOURS)
