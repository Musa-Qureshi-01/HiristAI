"""Deterministic eligibility filtering (eligible | ineligible | uncertain)."""

from __future__ import annotations

from dataclasses import dataclass

from hiristai_database.job_models import Job
from hiristai_database.matching_models import CandidatePreferences


@dataclass(frozen=True)
class EligibilityResult:
    status: str  # "eligible" | "ineligible" | "uncertain"
    reasons: list[str]


def evaluate_eligibility(
    *,
    job: Job,
    prefs: CandidatePreferences | None,
    candidate_years_exp: float | None,
) -> EligibilityResult:
    """Apply explicit deterministic constraints; missing data yields 'uncertain', never blind rejection."""
    reasons: list[str] = []
    ineligible = False
    uncertain = False

    if prefs is not None and prefs.excluded_companies:
        excluded_low = {c.strip().lower() for c in prefs.excluded_companies if c}
        if job.company_name.strip().lower() in excluded_low:
            ineligible = True
            reasons.append(f"Company '{job.company_name}' is in your excluded list.")

    if prefs is not None and prefs.work_modes:
        allowed_modes = {m.lower() for m in prefs.work_modes}
        if job.remote_type == "unknown":
            uncertain = True
            reasons.append("Job work mode (remote/hybrid/on-site) is not specified.")
        elif job.remote_type.lower() not in allowed_modes:
            ineligible = True
            reasons.append(
                f"Job work mode '{job.remote_type}' does not match your preferred modes ({', '.join(prefs.work_modes)})."
            )

    if (
        prefs is not None
        and prefs.preferred_countries
        and not prefs.open_to_relocation
        and job.remote_type != "remote"
    ):
        if job.country is None and job.region == "unknown":
            uncertain = True
            reasons.append("Job country/region is unspecified.")
        else:
            pref_set = {c.strip().lower() for c in prefs.preferred_countries}
            if (
                (job.country or "").lower() not in pref_set
                and job.region.lower() not in pref_set
            ):
                ineligible = True
                reasons.append(
                    f"Job location ({job.location_raw or job.region}) is outside your preferred countries."
                )

    if job.experience_min_years is not None:
        if candidate_years_exp is None:
            uncertain = True
            reasons.append(
                f"Role requests {job.experience_min_years:g}+ years; your experience years are not confirmed."
            )
        elif candidate_years_exp + 1.0 < job.experience_min_years:
            ineligible = True
            reasons.append(
                f"Role requests {job.experience_min_years:g}+ years vs {candidate_years_exp:g} confirmed years."
            )

    if ineligible:
        return EligibilityResult(status="ineligible", reasons=reasons)
    if uncertain:
        return EligibilityResult(status="uncertain", reasons=reasons)
    return EligibilityResult(status="eligible", reasons=reasons or ["Meets explicit preferences."])
