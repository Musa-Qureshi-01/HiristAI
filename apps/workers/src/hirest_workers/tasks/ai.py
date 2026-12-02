"""Intelligence-pool Celery tasks (`ai` and `enrichment` queues) using packages/ai."""

from __future__ import annotations

from typing import Any

from celery import shared_task
from pydantic import BaseModel, Field

from hirest_workers.contracts import EvidenceExtractInput, TaskResult


class CandidateEvidence(BaseModel):
    """Structured evidence extracted from a candidate's resume."""

    headline: str = Field(min_length=2)
    skills: list[str] = Field(default_factory=list)
    years_experience: float | None = None
    roles: list[str] = Field(default_factory=list)


class EnrichedJob(BaseModel):
    """Structured job requirements extracted from an external job posting."""

    role_title: str = Field(min_length=2)
    seniority: str
    required_skills: list[str] = Field(min_length=1)
    remote_policy: str


@shared_task(name="hirest_workers.tasks.ai.extract_resume_evidence")
def extract_resume_evidence(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Extract structured candidate evidence from parsed resume text via AIGateway."""
    from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

    payload = EvidenceExtractInput.model_validate(raw_payload)
    wrapped = wrap_untrusted_text("resume_text", payload.extracted_text)
    gateway = AIGateway.from_env()
    response = gateway.run_structured(
        prompt=(
            "Extract the candidate's headline, technical skills, estimated years of experience, "
            "and past job titles strictly from the resume below:\n\n"
            f"{wrapped}"
        ),
        response_schema=CandidateEvidence,
        tier=ModelTier.FAST,
    )
    return TaskResult(
        task_id=payload.task_id,
        status="extracted",
        detail=f"Extracted {len(response.data.skills)} skills via {response.model_used}.",
        metadata={
            "artifact_id": payload.artifact_id,
            "evidence": response.data.model_dump(),
            "tokens": response.usage.total_tokens,
        },
    ).model_dump()


@shared_task(name="hirest_workers.tasks.ai.enrich_job_listing")
def enrich_job_listing(task_id: str, job_id: str, raw_description: str) -> dict[str, Any]:
    """Enrich a normalized job listing using the versioned job_extraction v1 prompt."""
    from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

    gateway = AIGateway.from_env()
    response = gateway.run_prompt(
        prompt_id="job_extraction",
        version="v1",
        variables={"untrusted_job_text": wrap_untrusted_text("job_description", raw_description)},
        response_schema=EnrichedJob,
        tier=ModelTier.FAST,
    )
    return TaskResult(
        task_id=task_id,
        status="enriched",
        detail=f"Enriched job {job_id} via {response.model_used}.",
        metadata={"job_id": job_id, "enriched": response.data.model_dump()},
    ).model_dump()
