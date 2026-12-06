"""Deterministic-first application correlation for recruitment responses."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID


@dataclass(frozen=True)
class ApplicationCandidate:
    application_id: UUID
    company_name: str
    job_title: str
    destination_url: str
    confirmation_text: str = ""
    confirmation_url: str = ""
    external_job_id: str = ""


@dataclass(frozen=True)
class CorrelationMatch:
    application_id: UUID | None
    confidence: float
    needs_review: bool
    reason: str


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def correlate_response_to_application(
    *,
    employer_name: str,
    job_title: str,
    requisition_id: str,
    confirmation_id: str,
    sender_domain: str,
    candidates: list[ApplicationCandidate],
) -> CorrelationMatch:
    """Rank candidate applications using deterministic IDs first, then company/domain/title."""
    if not candidates:
        return CorrelationMatch(application_id=None, confidence=0.0, needs_review=True, reason="no_applications")

    scored: list[tuple[float, UUID, str]] = []
    emp_norm = _norm(employer_name)
    title_tokens = set(_norm(job_title).split())
    dom_low = sender_domain.lower()

    for app in candidates:
        score = 0.0
        reasons: list[str] = []

        if confirmation_id and (
            confirmation_id.lower() in app.confirmation_text.lower()
            or confirmation_id.lower() in app.confirmation_url.lower()
        ):
            score += 0.65
            reasons.append("confirmation_id")

        if requisition_id and (
            requisition_id.lower() in app.external_job_id.lower()
            or requisition_id.lower() in app.destination_url.lower()
        ):
            score += 0.50
            reasons.append("requisition_id")

        dest_host = (urlsplit(app.destination_url).hostname or "").lower()
        if dom_low and (dom_low in dest_host or (emp_norm and dom_low.split(".")[0] in emp_norm)):
            score += 0.25
            reasons.append("domain")

        comp_norm = _norm(app.company_name)
        if emp_norm and comp_norm and (emp_norm in comp_norm or comp_norm in emp_norm):
            score += 0.35
            reasons.append("employer_name")

        app_title_tokens = set(_norm(app.job_title).split())
        if title_tokens and app_title_tokens:
            overlap = len(title_tokens & app_title_tokens) / max(1, len(title_tokens))
            if overlap >= 0.5:
                score += 0.25
                reasons.append("job_title")

        if score > 0:
            scored.append((min(0.99, score), app.application_id, "+".join(reasons)))

    if not scored:
        return CorrelationMatch(application_id=None, confidence=0.0, needs_review=True, reason="unmatched")

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_id, best_reason = scored[0]
    runner_up = scored[1][0] if len(scored) > 1 else 0.0

    # Ambiguous if low confidence or close tie with another application
    if best_score < 0.70 or (runner_up > 0 and (best_score - runner_up) < 0.15):
        return CorrelationMatch(
            application_id=None,
            confidence=best_score,
            needs_review=True,
            reason=f"ambiguous:{best_reason}",
        )

    return CorrelationMatch(
        application_id=best_id,
        confidence=best_score,
        needs_review=False,
        reason=best_reason,
    )

