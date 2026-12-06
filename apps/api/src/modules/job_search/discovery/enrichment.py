"""Deterministic-first job enrichment with content-hash caching and optional AIGateway."""

from __future__ import annotations

import logging
from typing import Any

from hiristai_database.job_models import Job
from pydantic import BaseModel, Field

from .normalization import extract_experience_years, extract_skills_deterministic

logger = logging.getLogger(__name__)
ENRICHMENT_PROMPT_VERSION = "v1"


class LLMJobEnrichment(BaseModel):
    """Structured fields returned by AIGateway when LLM enrichment is invoked."""

    required_skills: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    remote_policy: str = "unknown"


def enrich_job_record(job: Job, *, use_llm: bool = False) -> bool:
    """Enrich a Job in-place using deterministic rules first, caching by content_hash."""
    if (
        job.enrichment_content_hash == job.content_hash
        and job.enrichment_prompt_version == ENRICHMENT_PROMPT_VERSION
    ):
        return False

    skills = extract_skills_deterministic(f"{job.title}\n{job.description_text}")
    exp_years = extract_experience_years(job.description_text)

    qualifications: list[str] = []
    for line in job.description_text.splitlines():
        low = line.lower()
        if any(k in low for k in ("bachelor", "master", "degree", "phd", "must have", "required")):
            cleaned = line.strip(" -•*\t")
            if 10 <= len(cleaned) <= 220:
                qualifications.append(cleaned)
        if len(qualifications) >= 5:
            break

    intelligence: dict[str, Any] = {
        "extraction_mode": "deterministic",
        "skills_count": len(skills),
        "has_salary": job.salary_min is not None or job.salary_max is not None,
    }

    if use_llm and len(skills) < 2 and len(job.description_text) >= 80:
        try:
            from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

            gateway = AIGateway.from_env()
            res = gateway.run_prompt(
                prompt_id="job_extraction",
                version=ENRICHMENT_PROMPT_VERSION,
                variables={
                    "untrusted_job_text": wrap_untrusted_text(
                        "job_description", job.description_text[:4000]
                    )
                },
                response_schema=LLMJobEnrichment,
                tier=ModelTier.FAST,
            )
            merged_skills = list(dict.fromkeys([*skills, *res.data.required_skills]))
            skills = merged_skills[:25]
            if res.data.qualifications:
                qualifications = res.data.qualifications[:5]
            intelligence["extraction_mode"] = "deterministic+llm"
            intelligence["llm_model"] = res.model_used
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.warning("Optional LLM enrichment skipped for job %s: %s", job.id, type(exc).__name__)

    job.skills = skills
    job.experience_min_years = exp_years
    job.qualifications = qualifications
    job.intelligence = intelligence
    job.enrichment_content_hash = job.content_hash
    job.enrichment_prompt_version = ENRICHMENT_PROMPT_VERSION
    return True
