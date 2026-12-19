"""Verify listing availability and record the result."""

from __future__ import annotations

from datetime import UTC, datetime
from html.parser import HTMLParser

import httpx
from hiristai_database.job_models import Company, Job, JobSource, JobSourceMapping, JobVerificationLog
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..discovery.company_presence import availability_presence
from ..discovery.career_registry import eligible_company_source
from ..providers.ats_snapshots import APPLY_HOSTS, apply_url_matches, official_apply_url
from ..security import UnsafeUrlError, safe_http_get
from .ghost_signals import compute_ghost_risk_signals


class _ApplicationForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = None
        self.application_marker = False
        self.present = False

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "form":
            self.fields = set()
            label = f"{fields.get('id') or ''} {fields.get('class') or ''}".lower().replace("_", "-")
            self.application_marker = "application-form" in label
        if tag == "input" and self.fields is not None:
            name = (fields.get("name") or fields.get("id") or "").lower()
            if name in {"email", "job_application[email]"} or fields.get("type") == "email":
                self.fields.add("email")
            if "resume" in name or name in {"first_name", "first-name", "name"}:
                self.fields.add("applicant")
            if "resume" in name:
                self.application_marker = True

    def handle_endtag(self, tag):
        if tag == "form" and self.fields is not None:
            self.present |= self.application_marker and self.fields == {"email", "applicant"}
            self.fields = None


def _verify_official_apply(db, company, job, client):
    rows = db.execute(select(JobSource, JobSourceMapping).join(
        JobSourceMapping, JobSourceMapping.source_id == JobSource.id,
    ).where(
        JobSourceMapping.job_id == job.id, JobSourceMapping.presence_active.is_(True), JobSource.enabled.is_(True),
    ))
    for source, mapping in rows:
        if not eligible_company_source(company, source, retry=True):
            continue
        expected = official_apply_url(source.provider_type, source.board_token_or_url, mapping.external_id)
        if not expected or job.apply_url != expected:
            continue
        hosts = APPLY_HOSTS[source.provider_type]
        response = safe_http_get(expected, client=client, allowed_hosts=hosts)
        if not apply_url_matches(expected, str(response.url), hosts):
            raise ValueError("Application redirect did not preserve the opening.")
        if response.status_code == 200:
            form = _ApplicationForm()
            form.feed(response.text)
            if not form.present:
                raise ValueError("No application form was confirmed for the opening.")
            db.refresh(job, with_for_update=True)
            if job.apply_url != expected:
                raise ValueError("Application link changed during verification.")
            mapping.recruitment_evidence = {
                **(mapping.recruitment_evidence or {}),
                "apply_verified_configuration": source.configuration_version,
            }
        elif response.status_code not in {404, 410}:
            raise ValueError("Official application path could not be verified.")
        return response.status_code
    raise ValueError("No enabled metadata-only source owns the application link.")


def apply_http_availability(db: Session, job: Job, http_status: int, now: datetime) -> tuple[str, str]:
    managed, active_mappings = availability_presence(db, job)
    if http_status in {404, 410}:
        if active_mappings > 1 or (managed and active_mappings):
            return "unreachable", f"URL returned HTTP {http_status}. Active source presence is retained."
        if not managed:
            job.status = "expired"
        job.verification_status = "expired"
        return "expired", f"Source returned HTTP {http_status}."
    if 200 <= http_status < 400:
        if not managed or active_mappings:
            job.status = "active"
        job.verification_status = "verified"
        job.last_verified_at = now
        detail = "URL available. A company sighting is required to reopen the listing." if managed and not active_mappings else ""
        return "active", detail
    job.verification_status = "failed"
    return "unreachable", f"Transient HTTP {http_status}; keeping existing job status."


def verify_job_availability(
    db: Session,
    job: Job,
    *,
    client: httpx.Client | None = None,
) -> JobVerificationLog:
    """Verify job URL availability; never close a job on transient network/5xx errors."""
    now = datetime.now(UTC)
    http_status: int | None = None
    outcome = "unreachable"
    detail = ""
    company = db.get(Company, job.company_id) if job.company_id else None
    metadata_only = company is not None and (company.career_validation or {}).get("metadata_only") is True

    try:
        if metadata_only:
            http_status = _verify_official_apply(db, company, job, client)
        else:
            response = safe_http_get(job.canonical_url, client=client)
            http_status = response.status_code
        outcome, detail = apply_http_availability(db, job, http_status, now)
        if metadata_only and http_status in {404, 410}:
            job.verification_status = "expired"
    except (httpx.HTTPError, UnsafeUrlError, RuntimeError, ValueError, TimeoutError, OSError) as exc:
        outcome = "unreachable"
        job.verification_status = "failed"
        detail = f"{type(exc).__name__}: {exc}"

    score, signals = (0.0, []) if metadata_only else compute_ghost_risk_signals(
        posted_at=job.posted_at,
        first_seen_at=job.first_seen_at,
        last_verified_at=job.last_verified_at,
        description_text=job.description_text,
        now=now,
    )
    job.ghost_risk_score = score
    job.ghost_risk_signals = signals

    log = JobVerificationLog(
        job_id=job.id,
        checked_at=now,
        http_status=http_status,
        outcome=outcome,
        detail=detail or None,
    )
    db.add(log)
    db.flush()
    return log
