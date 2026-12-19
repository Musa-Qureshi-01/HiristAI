"""Celery tasks for Candidate Context, Embeddings, Incremental Matching, and Stale Invalidation."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from celery import shared_task

logger = logging.getLogger(__name__)


def _ensure_api_on_path() -> None:
    api_root = Path(__file__).resolve().parents[4] / "apps" / "api"
    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))


def _get_session_factory():
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions

    engine = application_engine(database_url(os.environ))
    return engine, make_sessions(engine)


def _ensure_candidate_embedding(db, clerk_id: str) -> None:
    """Ensure CandidateEmbedding exists and matches the latest CandidateContextVersion."""
    from hirest_ai import AIGateway
    from hiristai_database.matching_models import CandidateEmbedding
    from src.modules.matching import repository as repo
    from src.modules.matching.service import _ensure_context_version

    profile = repo.get_profile_by_clerk_id(db, clerk_id)
    if profile is None or profile.deleted:
        return
    ctx = _ensure_context_version(db, profile)
    existing = db.get(CandidateEmbedding, profile.id)
    if existing is not None and existing.content_hash == ctx.content_hash:
        return
    try:
        gateway = AIGateway.from_env("packages/ai/.env")
        prefs = ctx.context_payload.get("preferences", {})
        ev_titles = [e.get("title", "") for e in ctx.context_payload.get("evidence", [])]
        text = (
            f"Target roles: {', '.join(prefs.get('target_roles') or [])}. "
            f"Skills & experience: {', '.join(ev_titles)}."
        )
        res = gateway.embed([text])
        vec = res.vectors[0]
        if existing is None:
            db.add(
                CandidateEmbedding(
                    profile_id=profile.id,
                    context_version_id=ctx.id,
                    model=res.model_used,
                    dimensions=res.dimensions,
                    content_hash=ctx.content_hash,
                    embedding=vec,
                )
            )
        else:
            existing.context_version_id = ctx.id
            existing.model = res.model_used
            existing.dimensions = res.dimensions
            existing.content_hash = ctx.content_hash
            existing.embedding = vec
        db.flush()
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        logger.warning("Candidate embedding skipped for %s: %s", clerk_id, type(exc).__name__)


@shared_task(name="hirest_workers.tasks.matching.refresh_candidate_matching")
def refresh_candidate_matching(clerk_id: str, use_ai: bool = False) -> dict:
    """Refresh persisted recommendations for a single candidate."""
    _ensure_api_on_path()
    from src.modules.matching.service import run_matching_for_user

    engine, sessions = _get_session_factory()
    try:
        with sessions.begin() as db:
            _ensure_candidate_embedding(db, clerk_id)
            run = run_matching_for_user(db, clerk_id, use_ai=use_ai)
            return run.model_dump(mode="json")
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.matching.embed_new_jobs")
def embed_new_jobs(batch_size: int = 20) -> dict:
    """Embed active jobs missing a current JobEmbedding via AIGateway."""
    from hirest_ai import AIGateway
    from hiristai_database.job_models import Job, metadata_only_job
    from hiristai_database.matching_models import JobEmbedding
    from sqlalchemy import select

    engine, sessions = _get_session_factory()
    embedded = 0
    try:
        gateway = AIGateway.from_env("packages/ai/.env")
        with sessions.begin() as db:
            jobs = db.scalars(
                select(Job).where(Job.status == "active", ~metadata_only_job()).limit(batch_size * 2)
            ).all()
            existing = {
                je.job_id: je.content_hash
                for je in db.scalars(
                    select(JobEmbedding).where(JobEmbedding.job_id.in_([j.id for j in jobs]))
                ).all()
            }
            pending = [j for j in jobs if existing.get(j.id) != j.content_hash][:batch_size]
            if not pending:
                return {"status": "ok", "embedded": 0}

            for start in range(0, len(pending), 10):
                chunk = pending[start : start + 10]
                texts = [
                    f"{j.title} at {j.company_name}. Skills: {', '.join(j.skills or [])}. {j.description_text[:600]}"
                    for j in chunk
                ]
                res = gateway.embed(texts)
                for job, vec in zip(chunk, res.vectors, strict=True):
                    row = db.get(JobEmbedding, job.id)
                    if row is None:
                        db.add(
                            JobEmbedding(
                                job_id=job.id,
                                model=res.model_used,
                                dimensions=res.dimensions,
                                content_hash=job.content_hash,
                                embedding=vec,
                            )
                        )
                    else:
                        row.model = res.model_used
                        row.dimensions = res.dimensions
                        row.content_hash = job.content_hash
                        row.embedding = vec
                    embedded += 1
        return {"status": "ok", "embedded": embedded}
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.matching.refresh_active_candidates")
def refresh_active_candidates(limit: int = 25) -> dict:
    """Incremental Beat task: refresh recommendations for active candidates."""
    _ensure_api_on_path()
    from hiristai_database.models import Profile
    from sqlalchemy import select
    from src.modules.matching.service import run_matching_for_user

    engine, sessions = _get_session_factory()
    refreshed = 0
    try:
        with sessions.begin() as db:
            profiles = db.scalars(
                select(Profile).where(Profile.deleted.is_(False)).limit(limit)
            ).all()
            for profile in profiles:
                run_matching_for_user(db, profile.clerk_id, use_ai=False)
                refreshed += 1
        return {"status": "ok", "candidates_refreshed": refreshed}
    finally:
        engine.dispose()
