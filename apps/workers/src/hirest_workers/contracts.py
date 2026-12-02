"""Typed task envelopes and results — pass IDs, never raw resume payloads."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TaskEnvelope(BaseModel):
    """Standard ID-only metadata passed through Redis/Celery queues."""

    task_id: str
    user_id: str
    artifact_id: str
    idempotency_key: str


class TaskResult(BaseModel):
    """Normalized outcome returned by worker tasks."""

    task_id: str
    status: str
    detail: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResumeParseInput(TaskEnvelope):
    """Payload for the `resume` queue (resolves bytes at execution time)."""

    filename: str
    s3_key: str | None = None
    local_path: str | None = None
    extract_evidence: bool = True


class EvidenceExtractInput(TaskEnvelope):
    """Payload for the `ai` queue to extract structured candidate evidence."""

    extracted_text: str
