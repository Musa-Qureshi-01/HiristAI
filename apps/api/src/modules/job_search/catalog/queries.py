"""Read the shared catalog within a caller-owned session."""

from uuid import UUID

from hiristai_database.job_models import Job, JobSourceMapping
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session


def search_jobs(
    db: Session, *, q: str | None, region: str | None, remote_type: str | None,
    seniority: str | None, employment_type: str | None, skill: str | None,
    status: str, sort: str, page: int, page_size: int,
) -> tuple[list[Job], int]:
    stmt = select(Job).where(Job.status == status)
    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Job.title.ilike(term),
                Job.company_name.ilike(term),
                Job.description_text.ilike(term),
            )
        )
    if region:
        stmt = stmt.where(Job.region == region)
    if remote_type:
        stmt = stmt.where(Job.remote_type == remote_type)
    if seniority:
        stmt = stmt.where(Job.seniority == seniority)
    if employment_type:
        stmt = stmt.where(Job.employment_type == employment_type)

    if sort == "ghost_risk_asc":
        stmt = stmt.order_by(Job.ghost_risk_score, Job.last_seen_at)
    elif sort == "posted_at":
        stmt = stmt.order_by(func.coalesce(Job.posted_at, Job.first_seen_at).desc())
    else:
        stmt = stmt.order_by(Job.last_seen_at.desc())

    start = (page - 1) * page_size
    stmt = stmt.order_by(Job.id)
    if skill and skill.strip():
        needle = skill.strip().lower()
        rows = [r for r in db.scalars(stmt) if any(needle in s.lower() for s in (r.skills or []))]
        return rows[start : start + page_size], len(rows)
    count = stmt.order_by(None).with_only_columns(func.count(Job.id))
    total = db.scalar(count)
    return list(db.scalars(stmt.offset(start).limit(page_size))), total or 0


def get_job_detail(db: Session, job_id: UUID) -> tuple[Job, list[JobSourceMapping]] | None:
    job = db.get(Job, job_id)
    if job is None:
        return None
    mappings = db.scalars(select(JobSourceMapping).where(JobSourceMapping.job_id == job_id)).all()
    return job, list(mappings)
