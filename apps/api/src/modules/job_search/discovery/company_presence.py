"""Persist positive observations and reconcile complete fenced company crawls."""

from collections import defaultdict

from hiristai_database.job_models import Job, JobSource, JobSourceMapping
from sqlalchemy import or_, select

from .company_classification import assess_india, role_category
from .ingestion import _upsert_job_from_raw
from .normalization import (
    canonicalize_url,
    compute_fingerprint,
    infer_region_and_country,
)


def extraction_evidence(fetched):
    return {
        "state": fetched.completeness,
        "pages_read": fetched.pages_read,
        "expected_count": fetched.expected_count,
        "observed_count": len(fetched.observed_ids or ()),
        "warnings": list(dict.fromkeys(fetched.warnings))[:20],
        **({"strategy": fetched.strategy} if fetched.strategy else {}),
        **({"quarantine_reason": fetched.quarantine_reason} if fetched.quarantine_reason else {}),
        **({"ai_recovery": fetched.recovery_outcome} if fetched.recovery_outcome is not None else {}),
    }


def _candidate_fingerprint(raw, source):
    country, region = infer_region_and_country(raw.location_raw, fallback_region=source.region)
    return compute_fingerprint(raw.company_name, raw.title, country or region)


def _merge_evidence(known, latest):
    if not known:
        return latest
    # A short or incomplete posting does not erase a prior explicit statement.
    if latest["status"] == "unknown" and not latest["evidence"]:
        return {**known, **{k: v for k, v in latest.items() if k not in {"status", "evidence"}}}
    evidence = {**known, **latest}
    # A new policy statement can supersede a previous location restriction.
    if latest["status"] == "eligible" and "location_restriction" not in latest:
        evidence.pop("location_restriction", None)
    return evidence


def _refresh_jobs(db, jobs, affected):
    if not affected:
        return
    db.flush()
    active = defaultdict(list)
    for mapping in db.scalars(select(JobSourceMapping).where(
        JobSourceMapping.job_id.in_(affected), JobSourceMapping.presence_active.is_(True),
    )):
        active[mapping.job_id].append(mapping)
    for job_id in affected:
        job = jobs[job_id]
        mappings = active[job_id]
        signals = {
            mapping.recruitment_evidence.get("status") for mapping in mappings
            if mapping.recruitment_evidence and mapping.recruitment_evidence.get("status") in {"eligible", "ineligible"}
        }
        conflicting = any(
            mapping.recruitment_evidence and mapping.recruitment_evidence.get("status") == "unknown"
            and mapping.recruitment_evidence.get("evidence") for mapping in mappings
        )
        job.india_eligibility = next(iter(signals)) if len(signals) == 1 and not conflicting else "unknown"
        if not mappings:
            job.status = "closed"


def persist_company_snapshot(db, company, source, run, fetched, *, now):
    """Apply observations once, under the caller's M4 source and fence locks."""
    if fetched.completeness == "failed":
        raise ValueError("Failed snapshots cannot write postings.")
    observed = fetched.observed_ids if fetched.observed_ids is not None else {raw.external_id for raw in fetched.jobs}
    validated = {raw.external_id for raw in fetched.jobs}
    complete = bool(observed) and fetched.completeness == "complete" and not fetched.warnings
    run.extraction_evidence = {**(run.extraction_evidence or {}), **extraction_evidence(fetched)}
    run.jobs_fetched = len(observed)
    classified = [(raw, role_category(raw.title)) for raw in fetched.jobs]
    candidates = [(raw, category) for raw, category in classified if category != "other"]

    # Each shared canonical job has one transaction applying lifecycle decisions at a time.
    # Unique canonical URL and mapping keys still guard concurrent first insertion.
    existing_ids = select(JobSourceMapping.job_id).where(JobSourceMapping.source_id == source.id)
    urls = {canonicalize_url(raw.source_url) for raw, _ in candidates}
    fingerprints = {_candidate_fingerprint(raw, source) for raw, _ in candidates}
    current = db.scalars(select(Job).where(or_(
        Job.id.in_(existing_ids), Job.canonical_url.in_(urls),
        (Job.company_id == company.id) & Job.fingerprint.in_(fingerprints),
    )).order_by(Job.id).with_for_update()).all()
    jobs = {job.id: job for job in current}
    by_url = {job.canonical_url: job for job in current}
    by_fingerprint = {job.fingerprint: job for job in current if job.status == "active"}
    mappings = {mapping.external_id: mapping for mapping in db.scalars(select(JobSourceMapping).where(
        JobSourceMapping.source_id == source.id,
    ))}
    for raw, category in candidates:
        outcome, job = _upsert_job_from_raw(
            db, source, raw, now=now, use_llm=False, mappings_cache=mappings,
            jobs_by_id=jobs, jobs_by_url=by_url, jobs_by_fp=by_fingerprint,
            verified_urls=True, verified_company=company,
        )
        mapping = mappings[raw.external_id]
        mapping.recruitment_evidence = _merge_evidence(mapping.recruitment_evidence, assess_india(raw))
        job.career_category = category
        counter = {"created": "jobs_created", "updated": "jobs_updated", "deduped": "jobs_deduped"}[outcome]
        setattr(run, counter, getattr(run, counter) + 1)

    affected = set()
    threshold = min(30, max(1, source.absence_threshold))
    for external_id, mapping in mappings.items():
        if external_id in validated:
            mapping.presence_active = True
            mapping.consecutive_absences = 0
            mapping.last_seen_at = now
            jobs[mapping.job_id].last_seen_at = now
            if jobs[mapping.job_id].status in {"closed", "expired"}:
                jobs[mapping.job_id].status = "active"
            affected.add(mapping.job_id)
        elif external_id not in observed and complete and mapping.presence_active and mapping.last_absence_run_id != run.id:
            mapping.consecutive_absences += 1
            mapping.last_absence_run_id = run.id
            if mapping.consecutive_absences >= threshold:
                mapping.presence_active = False
                affected.add(mapping.job_id)
    _refresh_jobs(db, jobs, affected)


def availability_presence(db, job):
    """Lock and read the same canonical presence seen by the fenced writer."""
    db.scalar(select(Job).where(Job.id == job.id).with_for_update().execution_options(populate_existing=True))
    mappings = db.execute(select(JobSourceMapping.presence_active, JobSource.source_kind).join(
        JobSource, JobSource.id == JobSourceMapping.source_id,
    ).where(JobSourceMapping.job_id == job.id)).all()
    return any(kind == "company_career" for _, kind in mappings), sum(active for active, _ in mappings)
