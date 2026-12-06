"""Career Ops-inspired bounded AI evaluator with strict evidence-reference validation."""

from __future__ import annotations

import json
import logging

from hiristai_database.job_models import Job
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
MATCH_PROMPT_VERSION = "v1"


class AIEvaluationOutput(BaseModel):
    """Structured Career Ops-style match evaluation returned by AIGateway."""

    assessment_summary: str = Field(min_length=10, max_length=1000)
    matched_requirements: list[str] = Field(default_factory=list)
    skill_gaps: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    suggested_next_steps: list[str] = Field(default_factory=list)


def evaluate_match_with_ai(
    *,
    candidate_context: dict,
    job: Job,
    valid_evidence_refs: set[str],
) -> AIEvaluationOutput | None:
    """Run bounded AI evaluation via packages/ai, rejecting unsupported evidence refs."""
    try:
        from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

        gateway = AIGateway.from_env("packages/ai/.env")
        job_payload = {
            "title": job.title,
            "company": job.company_name,
            "location": job.location_raw or job.region,
            "remote_type": job.remote_type,
            "skills": list(job.skills or []),
            "experience_min_years": job.experience_min_years,
            "qualifications": list(job.qualifications or []),
            "description_excerpt": job.description_text[:2500],
        }
        res = gateway.run_prompt(
            prompt_id="match_evaluate",
            version=MATCH_PROMPT_VERSION,
            variables={
                "candidate_context_json": json.dumps(candidate_context, indent=2)[:2500],
                "untrusted_job_json": wrap_untrusted_text(
                    "job_posting", json.dumps(job_payload, indent=2)
                ),
            },
            response_schema=AIEvaluationOutput,
            tier=ModelTier.STANDARD,
        )
        # Filter evidence_refs so only persisted/verifiable refs survive.
        if valid_evidence_refs:
            res.data.evidence_refs = [
                ref for ref in res.data.evidence_refs if ref in valid_evidence_refs
            ]
        return res.data
    except (ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.warning("AI match evaluation fallback for job %s: %s", job.id, type(exc).__name__)
        return None
