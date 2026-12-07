"""Deterministic Job Alert filter, freshness, and compensation policies (TASK-09C)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hiristai_database.job_models import Job


@dataclass(frozen=True)
class AlertEvalDecision:
    matched: bool
    reasons: list[str]
    compensation_unknown: bool
    posting_age_unknown: bool


def evaluate_job_against_filters(
    job: Job,
    *,
    filters: dict,
    include_unknown_compensation: bool = True,
    max_posting_age_days: int | None = None,
) -> AlertEvalDecision:
    """Deterministic pre-filter over normalized Job columns without LLM calls."""
    if job.status != "active":
        return AlertEvalDecision(False, [], False, False)

    reasons: list[str] = []
    title_l = (job.title or "").lower()
    desc_l = (job.description_text or "").lower()
    company_l = (job.company_name or "").lower()
    loc_l = f"{job.location_raw or ''} {job.country or ''} {job.region or ''}".lower()
    skills_l = {str(s).lower() for s in (job.skills or [])}

    excluded_companies = [c.lower() for c in (filters.get("excluded_companies") or []) if c]
    if any(exc in company_l for exc in excluded_companies):
        return AlertEvalDecision(False, [], False, False)

    excluded_kw = [k.lower() for k in (filters.get("excluded_keywords") or []) if k]
    if any(k in title_l or k in desc_l for k in excluded_kw):
        return AlertEvalDecision(False, [], False, False)

    target_titles = [t.lower() for t in (filters.get("target_titles") or []) if t]
    if target_titles:
        if not any(t in title_l for t in target_titles):
            return AlertEvalDecision(False, [], False, False)
        reasons.append("Matches target title")

    included_kw = [k.lower() for k in (filters.get("included_keywords") or []) if k]
    if included_kw:
        if not any(k in title_l or k in desc_l for k in included_kw):
            return AlertEvalDecision(False, [], False, False)
        reasons.append("Matches keywords")

    req_skills = [s.lower() for s in (filters.get("required_skills") or []) if s]
    if req_skills:
        matched_skills = [s for s in req_skills if s in skills_l or s in desc_l]
        if len(matched_skills) < len(req_skills):
            return AlertEvalDecision(False, [], False, False)
        reasons.append(f"Skills: {', '.join(matched_skills[:3])}")

    pref_companies = [c.lower() for c in (filters.get("preferred_companies") or []) if c]
    if pref_companies:
        if not any(c in company_l for c in pref_companies):
            return AlertEvalDecision(False, [], False, False)
        reasons.append("Preferred company")

    countries = [c.lower() for c in (filters.get("countries") or []) if c]
    if countries and not any(c in loc_l for c in countries):
        return AlertEvalDecision(False, [], False, False)

    remote_prefs = [r.lower() for r in (filters.get("remote_types") or []) if r]
    if remote_prefs:
        if (job.remote_type or "").lower() not in remote_prefs:
            return AlertEvalDecision(False, [], False, False)
        reasons.append(f"Work mode: {job.remote_type}")

    emp_types = [e.lower() for e in (filters.get("employment_types") or []) if e]
    if emp_types and (job.employment_type or "").lower() not in emp_types:
        return AlertEvalDecision(False, [], False, False)

    seniorities = [s.lower() for s in (filters.get("seniorities") or []) if s]
    if seniorities and (job.seniority or "").lower() not in seniorities:
        return AlertEvalDecision(False, [], False, False)

    # Freshness: distinguish posted_at vs first_seen_at honestly
    posting_age_unknown = job.posted_at is None
    if max_posting_age_days is not None:
        ref_dt = job.posted_at or job.first_seen_at
        if ref_dt is not None:
            ref_utc = ref_dt if ref_dt.tzinfo else ref_dt.replace(tzinfo=UTC)
            if ref_utc < datetime.now(UTC) - timedelta(days=max_posting_age_days):
                return AlertEvalDecision(False, [], False, posting_age_unknown)

    # Compensation: never claim unknown salary satisfies a minimum
    min_sal = filters.get("salary_min")
    comp_unknown = job.salary_max is None and job.salary_min is None
    if min_sal is not None:
        if comp_unknown:
            if not include_unknown_compensation:
                return AlertEvalDecision(False, [], True, posting_age_unknown)
            reasons.append("Compensation not listed")
        else:
            effective_sal = job.salary_max if job.salary_max is not None else job.salary_min
            if effective_sal is not None and effective_sal < int(min_sal):
                return AlertEvalDecision(False, [], False, posting_age_unknown)
            reasons.append("Meets compensation filter")

    if not reasons:
        reasons.append("Matches alert filters")

    return AlertEvalDecision(
        matched=True,
        reasons=reasons,
        compensation_unknown=comp_unknown,
        posting_age_unknown=posting_age_unknown,
    )
