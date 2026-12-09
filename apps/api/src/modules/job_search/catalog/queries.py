"""Read the shared catalog within a caller-owned session."""

from uuid import UUID

from hiristai_database.job_models import Job, JobSourceMapping
from hiristai_database.matching_models import Recommendation
from hiristai_database.models import Profile
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session


def search_jobs(
    db: Session,
    *,
    q: str | None,
    region: str | None,
    remote_type: str | None,
    seniority: str | None,
    employment_type: str | None,
    skill: str | None,
    status: str,
    sort: str,
    page: int,
    page_size: int,
    clerk_id: str,
    roles: list[str],
) -> tuple[list, int]:
    profile_id = (
        select(Profile.id).where(Profile.clerk_id == clerk_id).scalar_subquery()
    )
    score = Recommendation.rank_score
    stmt = (
        select(Job, score)
        .outerjoin(
            Recommendation,
            and_(
                Recommendation.job_id == Job.id,
                Recommendation.profile_id == profile_id,
                Recommendation.stale.is_(False),
            ),
        )
        .where(Job.status == status, Job.verification_status == "verified")
    )
    # Saved titles determine membership; a candidate score only changes the order.
    if roles:
        stmt = stmt.where(
            or_(*(Job.title.icontains(role, autoescape=True) for role in roles))
        )
    if sort == "match":
        stmt = stmt.order_by(score.desc().nullslast())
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
        if db.get_bind().dialect.name == "postgresql":
            elements = (
                func.jsonb_array_elements_text(Job.skills)
                .table_valued("value")
                .render_derived()
            )
        else:
            elements = func.json_each(Job.skills).table_valued("value")
        stmt = stmt.where(
            select(1)
            .select_from(elements)
            .where(elements.c.value.icontains(skill.strip(), autoescape=True))
            .exists()
        )
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    return list(db.execute(stmt.offset(start).limit(page_size))), total or 0


def get_job_detail(db: Session, job_id: UUID) -> tuple[Job, list[JobSourceMapping]] | None:
    job = db.scalar(select(Job).where(
        Job.id == job_id,
        Job.status == "active",
        Job.verification_status == "verified",
    ))
    if job is None:
        return None
    mappings = db.scalars(select(JobSourceMapping).where(JobSourceMapping.job_id == job_id)).all()
    return job, list(mappings)
