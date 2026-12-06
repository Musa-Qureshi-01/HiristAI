"""Versioned deterministic scoring policy (35/25/20/10/10), RRF, and cosine similarity."""

from __future__ import annotations

import math
from dataclasses import dataclass

from hiristai_database.job_models import Job
from hiristai_database.matching_models import CandidatePreferences

from .taxonomy import normalize_skills, related_skills_for

SCORING_POLICY_VERSION = "v1"

WEIGHTS = {
    "technical_skills": 0.35,
    "professional_experience": 0.25,
    "project_domain_relevance": 0.20,
    "education_qualifications": 0.10,
    "career_preferences": 0.10,
}


@dataclass(frozen=True)
class DeterministicScoreResult:
    overall_score: float
    evidence_confidence: float
    dimension_scores: dict[str, float | None]
    matched_requirements: list[str]
    skill_gaps: list[str]
    unknown_requirements: list[str]
    reasons: list[str]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity in [0.0, 1.0] safely."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=False))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    raw = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, (raw + 1.0) / 2.0 if raw < 0 else raw))


def reciprocal_rank_fusion(ranked_lists: list[list[str]], *, k: int = 60) -> dict[str, float]:
    """Combine multiple ranked job ID lists via Reciprocal Rank Fusion (RRF)."""
    scores: dict[str, float] = {}
    for lst in ranked_lists:
        for rank, item_id in enumerate(lst, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return scores


def score_candidate_job(
    *,
    job: Job,
    candidate_skills: list[str],
    candidate_years_exp: float | None,
    candidate_roles: list[str],
    candidate_education: list[str],
    candidate_projects: list[str],
    prefs: CandidatePreferences | None,
    feedback_boost: float = 0.0,
) -> DeterministicScoreResult:
    """Score candidate-job fit without fabricating missing evidence."""
    cand_skills_norm = normalize_skills(candidate_skills)
    cand_set = {s.lower() for s in cand_skills_norm}
    job_skills_norm = normalize_skills(list(job.skills or []))

    matched: list[str] = []
    gaps: list[str] = []
    unknown: list[str] = []
    reasons: list[str] = []

    # 1. Technical skills (35%)
    if not job_skills_norm:
        skills_score: float | None = None
        unknown.append("Job listing did not specify structured technical skills.")
    else:
        hits = 0.0
        for req_skill in job_skills_norm:
            if req_skill.lower() in cand_set:
                hits += 1.0
                matched.append(f"Skill matched: {req_skill}")
            elif any(rel.lower() in cand_set for rel in related_skills_for(req_skill)):
                hits += 0.35
                gaps.append(f"{req_skill} (related experience present, not equivalent)")
            else:
                gaps.append(req_skill)
        skills_score = min(1.0, hits / len(job_skills_norm))
        if matched:
            reasons.append(f"Matched {len(matched)}/{len(job_skills_norm)} listed skills")

    # 2. Experience (25%)
    if job.experience_min_years is None:
        exp_score: float | None = None
        unknown.append("Minimum years of experience not specified.")
    elif candidate_years_exp is None:
        exp_score = None
        unknown.append(f"Role requests {job.experience_min_years:g}+ yrs; candidate experience unconfirmed.")
    else:
        ratio = candidate_years_exp / max(job.experience_min_years, 1.0)
        exp_score = min(1.0, ratio)
        if exp_score >= 0.9:
            reasons.append(f"Experience ({candidate_years_exp:g} yrs) meets {job.experience_min_years:g}+ yrs")

    # 3. Project & domain relevance (20%)
    title_tokens = {
        t for t in (job.normalized_title or job.title or "").lower().split() if len(t) > 2
    }
    cand_domain_text = " ".join([*candidate_roles, *candidate_projects]).lower()
    if not title_tokens:
        domain_score: float | None = None
    elif not cand_domain_text.strip():
        domain_score = None
        unknown.append("No confirmed project or role titles in candidate context.")
    else:
        overlap = sum(1 for tok in title_tokens if tok in cand_domain_text)
        domain_score = min(1.0, overlap / max(1, min(len(title_tokens), 3)))
        if domain_score >= 0.5:
            reasons.append("Role title aligns with your background")

    # 4. Education & qualifications (10%)
    job_quals = list(job.qualifications or [])
    if not job_quals:
        edu_score: float | None = None
    elif not candidate_education:
        edu_score = None
        unknown.append("Education evidence not yet confirmed.")
    else:
        edu_text = " ".join(candidate_education).lower()
        edu_hits = sum(
            1
            for q in job_quals
            if any(w in edu_text for w in q.lower().split() if len(w) > 4)
        )
        edu_score = min(1.0, edu_hits / len(job_quals)) if edu_hits else 0.4

    # 5. Career preferences (10%)
    if prefs is None:
        pref_score: float | None = None
    else:
        pref_checks = 0
        pref_hits = 0
        if prefs.target_roles:
            pref_checks += 1
            if any(r.lower() in job.title.lower() or job.title.lower() in r.lower() for r in prefs.target_roles):
                pref_hits += 1
                reasons.append("Matches target role preference")
        if prefs.work_modes and job.remote_type != "unknown":
            pref_checks += 1
            if job.remote_type.lower() in {m.lower() for m in prefs.work_modes}:
                pref_hits += 1
        pref_score = (pref_hits / pref_checks) if pref_checks else None

    dims = {
        "technical_skills": skills_score,
        "professional_experience": exp_score,
        "project_domain_relevance": domain_score,
        "education_qualifications": edu_score,
        "career_preferences": pref_score,
    }

    # Re-normalize weights across known dimensions so missing evidence doesn't blindly zero out.
    available_weight = sum(WEIGHTS[k] for k, v in dims.items() if v is not None)
    if available_weight == 0.0:
        overall = 0.0
    else:
        weighted_sum = sum(WEIGHTS[k] * v for k, v in dims.items() if v is not None)
        overall = weighted_sum / available_weight

    # Apply bounded candidate feedback adjustment (+/- 0.08 max)
    overall = max(0.0, min(1.0, overall + max(-0.08, min(0.08, feedback_boost))))
    confidence = round(available_weight, 2)

    return DeterministicScoreResult(
        overall_score=round(overall, 4),
        evidence_confidence=confidence,
        dimension_scores=dims,
        matched_requirements=matched[:12],
        skill_gaps=gaps[:12],
        unknown_requirements=unknown[:8],
        reasons=reasons[:5],
    )
