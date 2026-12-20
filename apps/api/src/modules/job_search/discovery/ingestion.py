"""Transactional job ingestion, deduplication, circuit-breaker tracking, and verification."""

from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from hiristai_database.job_models import (
    Company,
    DiscoveryRun,
    Job,
    JobSource,
    JobSourceMapping,
    OutboxEvent,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..providers.contracts import JobProvider, ProviderFetchResult, RawJobPosting
from ..providers.registry import REMOTE_FEED_TYPES, get_provider
from ..security import (
    UnsafeUrlError,
    sanitize_external_html,
    validate_outbound_url,
)
from ..verification.ghost_signals import compute_ghost_risk_signals
from .enrichment import enrich_job_record
from .normalization import (
    canonicalize_url,
    compute_content_hash,
    compute_fingerprint,
    infer_employment_type,
    infer_region_and_country,
    infer_remote_type,
    infer_seniority,
    normalize_text_key,
)

CIRCUIT_FAILURE_THRESHOLD = 3
CIRCUIT_COOLDOWN_MINUTES = 15
logger = logging.getLogger(__name__)


def _get_or_create_company(
    db: Session,
    name: str,
    region: str,
    cache: dict[str, Company] | None = None,
) -> Company:
    norm = normalize_text_key(name) or "unknown"
    if cache is not None and norm in cache:
        return cache[norm]
    company = db.scalar(select(Company).where(Company.normalized_name == norm))
    if company is None:
        company = Company(id=uuid4(), name=name[:255], normalized_name=norm[:255], region=region)
        db.add(company)
        if cache is not None:
            cache[norm] = company
        else:
            db.flush()
    elif cache is not None:
        cache[norm] = company
    return company


def _upsert_job_from_raw(
    db: Session,
    source: JobSource,
    raw: RawJobPosting,
    *,
    now: datetime,
    use_llm: bool,
    mappings_cache: dict[str, JobSourceMapping] | None = None,
    jobs_by_id: dict | None = None,
    jobs_by_url: dict[str, Job] | None = None,
    jobs_by_fp: dict[str, Job] | None = None,
    companies_cache: dict[str, Company] | None = None,
    verified_urls: bool = False,
    verified_company: Company | None = None,
) -> tuple[str, Job]:
    """Normalize, deduplicate, and upsert a single posting. Returns ('created'|'updated'|'deduped', Job)."""
    metadata_only = verified_company is not None and (source.config or {}).get("metadata_only") is True
    clean_desc = "" if metadata_only else sanitize_external_html(raw.description_html_or_text)
    content_hash = compute_content_hash(clean_desc)
    canonical = canonicalize_url(raw.source_url)
    if not verified_urls:
        validate_outbound_url(canonical)
    apply_url = canonicalize_url(raw.apply_url) if raw.apply_url else canonical

    country, region = infer_region_and_country(raw.location_raw, fallback_region=source.region)
    remote_type = infer_remote_type(raw.remote_hint, raw.location_raw, raw.title)
    emp_type = infer_employment_type(raw.employment_type_hint, raw.title)
    seniority = infer_seniority(raw.title)
    fingerprint = compute_fingerprint(raw.company_name, raw.title, country or region)
    company = verified_company or _get_or_create_company(db, raw.company_name, region, cache=companies_cache)
    if not metadata_only and (company.career_validation or {}).get("metadata_only") is True:
        raise ValueError("This company requires metadata-only collection.")
    if metadata_only:
        country, region = "IN", "india"
        remote_type = emp_type = seniority = "unknown"

    mapping = (
        mappings_cache.get(raw.external_id)
        if mappings_cache is not None
        else db.scalar(
            select(JobSourceMapping).where(
                JobSourceMapping.source_id == source.id,
                JobSourceMapping.external_id == raw.external_id,
            )
        )
    )
    if mapping is not None:
        job = jobs_by_id.get(mapping.job_id) if jobs_by_id is not None else db.get(Job, mapping.job_id)
        assert job is not None
        mapping.last_seen_at = now
        job.last_seen_at = now
        if verified_company is not None:
            mapping.source_url = canonical
            if metadata_only:
                job.title = raw.title[:512]
                job.normalized_title = normalize_text_key(raw.title)[:512]
                job.location_raw = raw.location_raw[:255] if raw.location_raw else None
                if job.apply_url != apply_url:
                    job.apply_url = apply_url
                    job.verification_status = "unverified"
                    job.last_verified_at = None
                return "updated", job
            if clean_desc:
                mapping.raw_hash = content_hash
                job.content_hash = content_hash
                job.description_text = clean_desc
            job.title = raw.title[:512]
            job.normalized_title = normalize_text_key(raw.title)[:512]
            if raw.location_raw:
                job.location_raw = raw.location_raw[:255]
                job.country = country or job.country
                if country:
                    job.region = region
            for key, value in (("remote_type", remote_type), ("employment_type", emp_type), ("seniority", seniority)):
                if value != "unknown":
                    setattr(job, key, value)
            for key in ("salary_min", "salary_max", "salary_currency", "posted_at"):
                if (value := getattr(raw, key)) is not None:
                    setattr(job, key, value)
            enrich_job_record(job)
            return "updated", job
        mapping.raw_hash = content_hash
        if job.content_hash != content_hash or job.title != raw.title:
            job.title = raw.title[:512]
            job.normalized_title = normalize_text_key(raw.title)[:512]
            job.description_text = clean_desc
            job.content_hash = content_hash
            job.location_raw = raw.location_raw
            job.country = country
            job.region = region
            job.remote_type = remote_type
            job.employment_type = emp_type
            job.seniority = seniority
            enrich_job_record(job, use_llm=use_llm)
        return "updated", job

    # Cross-source deduplication: match by canonical URL first, then active fingerprint.
    existing = (
        jobs_by_url.get(canonical)
        if jobs_by_url is not None
        else db.scalar(select(Job).where(Job.canonical_url == canonical))
    )
    if existing is None and not metadata_only:
        existing = (
            jobs_by_fp.get(fingerprint)
            if jobs_by_fp is not None
            else db.scalar(select(Job).where(Job.fingerprint == fingerprint, Job.status == "active"))
        )

    if existing is not None:
        existing.last_seen_at = now
        new_mapping = JobSourceMapping(
            id=uuid4(),
            job_id=existing.id,
            source_id=source.id,
            external_id=raw.external_id,
            source_url=canonical,
            raw_hash=content_hash,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(new_mapping)
        if mappings_cache is not None:
            mappings_cache[raw.external_id] = new_mapping
        score, signals = compute_ghost_risk_signals(
            posted_at=existing.posted_at,
            first_seen_at=existing.first_seen_at,
            last_verified_at=existing.last_verified_at,
            description_text=existing.description_text,
            repost_count=2,
            now=now,
        )
        existing.ghost_risk_score = score
        existing.ghost_risk_signals = signals
        return "deduped", existing

    score, signals = (0.0, []) if metadata_only else compute_ghost_risk_signals(
        posted_at=raw.posted_at,
        first_seen_at=now,
        last_verified_at=None,
        description_text=clean_desc,
        repost_count=1,
        now=now,
    )
    job = Job(
        id=uuid4(),
        company_id=company.id,
        company_name=raw.company_name[:255],
        title=raw.title[:512],
        normalized_title=normalize_text_key(raw.title)[:512],
        canonical_url=canonical[:1024],
        apply_url=apply_url[:1024],
        location_raw=raw.location_raw[:255] if raw.location_raw else None,
        country=country,
        region=region,
        remote_type=remote_type,
        employment_type=emp_type,
        seniority=seniority,
        salary_min=raw.salary_min,
        salary_max=raw.salary_max,
        salary_currency=raw.salary_currency,
        description_text=clean_desc,
        content_hash=content_hash,
        fingerprint=fingerprint,
        posted_at=raw.posted_at,
        first_seen_at=now,
        last_seen_at=now,
        status="active",
        verification_status="unverified",
        last_verified_at=None,
        ghost_risk_score=score,
        ghost_risk_signals=signals,
    )
    db.add(job)
    if not metadata_only:
        enrich_job_record(job, use_llm=use_llm)

    if jobs_by_id is not None:
        jobs_by_id[job.id] = job
    if jobs_by_url is not None:
        jobs_by_url[job.canonical_url] = job
    if jobs_by_fp is not None:
        jobs_by_fp[job.fingerprint] = job

    new_mapping = JobSourceMapping(
        id=uuid4(),
        job_id=job.id,
        source_id=source.id,
        external_id=raw.external_id,
        source_url=canonical,
        raw_hash=content_hash,
        first_seen_at=now,
        last_seen_at=now,
    )
    db.add(new_mapping)
    if mappings_cache is not None:
        mappings_cache[raw.external_id] = new_mapping
    if not metadata_only:
        db.add(OutboxEvent(
            id=uuid4(),
            aggregate_type="job",
            aggregate_id=str(job.id),
            event_type="job.discovered",
            payload={"job_id": str(job.id), "source_id": str(source.id)},
            idempotency_key=f"job.discovered:{job.id}:{content_hash[:16]}",
        ))
    return "created", job


def persist_discovery_postings(
    db: Session,
    source: JobSource,
    run: DiscoveryRun,
    fetched: ProviderFetchResult,
    *,
    now: datetime,
    use_llm: bool = False,
    verified_urls: bool = False,
) -> None:
    """Persist one fetched result without refetching the provider."""
    if source.provider_type.lower() in REMOTE_FEED_TYPES or fetched.provider_type.lower() in REMOTE_FEED_TYPES:
        raise ValueError("Remote feed publication is disabled pending release approval.")
    run.jobs_fetched = len(fetched.jobs)

    mappings_cache = {
        m.external_id: m
        for m in db.scalars(
            select(JobSourceMapping).where(JobSourceMapping.source_id == source.id)
        ).all()
    }
    companies_cache = {c.normalized_name: c for c in db.scalars(select(Company)).all()}
    active_jobs = db.scalars(select(Job)).all()
    jobs_by_id = {j.id: j for j in active_jobs}
    jobs_by_url = {j.canonical_url: j for j in active_jobs}
    jobs_by_fp = {j.fingerprint: j for j in active_jobs if j.status == "active"}

    rejections: Counter[str] = Counter()
    for raw in fetched.jobs:
        if not raw.title or not raw.source_url:
            rejections["missing_title_or_source_url"] += 1
            continue
        try:
            outcome, _ = _upsert_job_from_raw(
                db,
                source,
                raw,
                now=now,
                use_llm=use_llm,
                mappings_cache=mappings_cache,
                jobs_by_id=jobs_by_id,
                jobs_by_url=jobs_by_url,
                jobs_by_fp=jobs_by_fp,
                companies_cache=companies_cache,
                verified_urls=verified_urls,
            )
            if outcome == "created":
                run.jobs_created += 1
            elif outcome == "updated":
                run.jobs_updated += 1
            else:
                run.jobs_deduped += 1
        except UnsafeUrlError:
            rejections["unsafe_url"] += 1
            continue
        except ValueError:
            rejections["invalid_value"] += 1
            continue

    if rejections:
        # Fixed reason labels only: never log provider content or exception messages.
        logger.warning(
            "Job postings rejected run_id=%s source_id=%s rejected=%d reasons=%s",
            run.id, source.id, sum(rejections.values()), dict(sorted(rejections.items())),
        )


def run_source_discovery(
    db: Session,
    source: JobSource,
    *,
    provider: JobProvider | None = None,
    use_llm: bool = False,
) -> DiscoveryRun:
    """Execute one idempotent discovery run with circuit-breaker protection."""
    now = datetime.now(UTC)
    if source.provider_type.lower() in REMOTE_FEED_TYPES:
        run = DiscoveryRun(
            source_id=source.id, status="failed", started_at=now, finished_at=now,
            duration_ms=0.0, error_message="Remote feed collection is disabled pending release approval.",
        )
        db.add(run)
        db.flush()
        return run
    if source.source_kind == "company_career":
        run = DiscoveryRun(
            source_id=source.id, status="failed", started_at=now, finished_at=now,
            duration_ms=0.0, error_message="Company career collection is disabled.",
        )
        db.add(run)
        db.flush()
        return run
    if source.circuit_open_until is not None:
        open_until = (
            source.circuit_open_until
            if source.circuit_open_until.tzinfo
            else source.circuit_open_until.replace(tzinfo=UTC)
        )
        if open_until > now:
            run = DiscoveryRun(
                source_id=source.id,
                status="failed",
                started_at=now,
                finished_at=now,
                duration_ms=0.0,
                error_message="Circuit breaker is open for this source.",
            )
            db.add(run)
            db.flush()
            return run

    run = DiscoveryRun(source_id=source.id, status="running", started_at=now)
    db.add(run)
    db.flush()

    started = time.perf_counter()
    try:
        adapter = provider or get_provider(source.provider_type)
        fetched = adapter.fetch_jobs(source.board_token_or_url, config=source.config)
        persist_discovery_postings(db, source, run, fetched, now=now, use_llm=use_llm)
        run.status = "completed"
        run.finished_at = datetime.now(UTC)
        run.duration_ms = round((time.perf_counter() - started) * 1000.0, 2)

        source.consecutive_failures = 0
        source.circuit_open_until = None
        source.health_status = "healthy"
        source.last_success_at = run.finished_at
        source.last_error = None
    except (httpx.HTTPError, UnsafeUrlError, RuntimeError, ValueError, TimeoutError, OSError) as exc:
        run.status = "failed"
        run.finished_at = datetime.now(UTC)
        run.duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        run.error_message = f"{type(exc).__name__}: {exc}"

        source.consecutive_failures += 1
        source.last_error = run.error_message
        if source.consecutive_failures >= CIRCUIT_FAILURE_THRESHOLD:
            source.health_status = "open"
            source.circuit_open_until = run.finished_at + timedelta(minutes=CIRCUIT_COOLDOWN_MINUTES)
        else:
            source.health_status = "degraded"
    db.flush()
    return run
