"""Application service for Candidate Context, Hybrid Retrieval, Matching, and Feedback."""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from hiristai_database.job_models import Job, OutboxEvent, metadata_only_job
from hiristai_database.matching_models import (
    CandidateContextVersion,
    CandidateEvidence,
    MatchEvaluation,
    MatchingRun,
    Recommendation,
    RecommendationFeedback,
)
from hiristai_database.models import Profile
from sqlalchemy import select
from sqlalchemy.orm import Session
from src.modules.jobs.normalizer import (
    extract_experience_years,
    extract_skills_deterministic,
)
from src.modules.matching import repository as repo
from src.modules.matching.domain.eligibility import evaluate_eligibility
from src.modules.matching.domain.scoring import (
    SCORING_POLICY_VERSION,
    cosine_similarity,
    reciprocal_rank_fusion,
    score_candidate_job,
)
from src.modules.matching.domain.taxonomy import TAXONOMY_VERSION, normalize_skills
from src.modules.matching.infrastructure.ai_evaluator import (
    MATCH_PROMPT_VERSION,
    evaluate_match_with_ai,
)
from src.modules.matching.schemas import (
    CandidateContextView,
    CandidateEvidencePatch,
    CandidateEvidenceView,
    CandidatePreferencesPatch,
    CandidatePreferencesView,
    FeedbackCreate,
    MatchDetailView,
    MatchingRunView,
    RecommendationFeedResponse,
    RecommendationItemView,
    SkillGapItem,
)


def _require_active_profile(db: Session, clerk_id: str) -> Profile:
    profile = repo.get_profile_by_clerk_id(db, clerk_id)
    if profile is None:
        profile = Profile(clerk_id=clerk_id)
        db.add(profile)
        db.flush()
    if profile.deleted:
        raise HTTPException(403, "This account has been deleted.")
    return profile


def _sync_evidence_from_resume(db: Session, profile: Profile) -> None:
    """Extract deterministic skills/experience from parsed resume text if not already extracted."""
    parse = repo.get_latest_resume_parse(db, profile)
    if parse is None or parse.status != "parsed" or not parse.result:
        return
    content = str(parse.result.get("content") or "")
    if not content.strip():
        return

    ref = f"resume:{parse.upload_id}"
    existing_keys = {
        (ev.category, ev.canonical_key)
        for ev in repo.list_evidence(db, profile.id, include_removed=True)
    }

    for skill in normalize_skills(extract_skills_deterministic(content)):
        key = skill.lower()
        if ("skill", key) not in existing_keys:
            db.add(
                CandidateEvidence(
                    profile_id=profile.id,
                    category="skill",
                    title=skill,
                    canonical_key=key,
                    source_type="document_extracted",
                    evidence_ref=ref,
                    confirmed=False,
                )
            )
            existing_keys.add(("skill", key))

    years = extract_experience_years(content)
    if years is not None and ("experience", "total_years") not in existing_keys:
        db.add(
            CandidateEvidence(
                profile_id=profile.id,
                category="experience",
                title=f"{years:g} years experience",
                canonical_key="total_years",
                years=years,
                source_type="document_extracted",
                evidence_ref=ref,
                confirmed=False,
            )
        )
    db.flush()


def _ensure_context_version(db: Session, profile: Profile) -> CandidateContextVersion:
    _sync_evidence_from_resume(db, profile)
    prefs = repo.get_or_create_preferences(db, profile)
    evidence_rows = repo.list_evidence(db, profile.id)

    payload = {
        "preferences": {
            "target_roles": prefs.target_roles,
            "preferred_countries": prefs.preferred_countries,
            "preferred_locations": prefs.preferred_locations,
            "work_modes": prefs.work_modes,
            "open_to_relocation": prefs.open_to_relocation,
            "excluded_companies": prefs.excluded_companies,
            "expected_salary_min": prefs.expected_salary_min,
            "salary_currency": prefs.salary_currency,
        },
        "evidence": [
            {
                "id": str(ev.id),
                "category": ev.category,
                "title": ev.title,
                "canonical_key": ev.canonical_key,
                "years": ev.years,
                "source_type": ev.source_type,
                "confirmed": ev.confirmed,
            }
            for ev in evidence_rows
        ],
    }
    content_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    latest = repo.get_latest_context_version(db, profile.id)
    if latest is not None and latest.content_hash == content_hash:
        return latest

    next_ver = (latest.version + 1) if latest is not None else 1
    ctx = CandidateContextVersion(
        profile_id=profile.id,
        version=next_ver,
        content_hash=content_hash,
        context_payload=payload,
    )
    db.add(ctx)
    db.flush()
    return ctx


def get_context_view(db: Session, clerk_id: str) -> CandidateContextView:
    profile = _require_active_profile(db, clerk_id)
    ctx = _ensure_context_version(db, profile)
    prefs = repo.get_or_create_preferences(db, profile)
    evidence_rows = repo.list_evidence(db, profile.id)
    parse = repo.get_latest_resume_parse(db, profile)

    return CandidateContextView(
        profile_id=profile.id,
        context_version=ctx.version,
        content_hash=ctx.content_hash,
        preferences=CandidatePreferencesView(
            target_roles=list(prefs.target_roles or []),
            industries=list(prefs.industries or []),
            preferred_locations=list(prefs.preferred_locations or []),
            preferred_countries=list(prefs.preferred_countries or []),
            expected_salary_min=prefs.expected_salary_min,
            expected_salary_max=prefs.expected_salary_max,
            salary_currency=prefs.salary_currency,
            preferred_seniorities=list(prefs.preferred_seniorities or []),
            preferred_employment_types=list(prefs.preferred_employment_types or []),
            work_modes=[m.lower() for m in (prefs.work_modes or [])],
            open_to_relocation=prefs.open_to_relocation,
            work_authorization=prefs.work_authorization,
            requires_sponsorship=prefs.requires_sponsorship,
            excluded_companies=list(prefs.excluded_companies or []),
        ),
        evidence=[
            CandidateEvidenceView(
                id=ev.id,
                category=ev.category,
                title=ev.title,
                canonical_key=ev.canonical_key,
                detail=ev.detail,
                years=ev.years,
                source_type=ev.source_type,
                evidence_ref=ev.evidence_ref,
                confirmed=ev.confirmed,
                removed=ev.removed,
            )
            for ev in evidence_rows
        ],
        resume_parse_status=parse.status if parse else None,
        updated_at=ctx.created_at,
    )


def update_preferences(
    db: Session, clerk_id: str, patch: CandidatePreferencesPatch
) -> CandidateContextView:
    profile = _require_active_profile(db, clerk_id)
    prefs = repo.get_or_create_preferences(db, profile)
    for field, value in patch.model_dump(exclude_unset=True).items():
        setattr(prefs, field, value)
    repo.mark_recommendations_stale(db, profile.id)
    db.flush()
    return get_context_view(db, clerk_id)


def update_evidence_item(
    db: Session, clerk_id: str, evidence_id: UUID, patch: CandidateEvidencePatch
) -> CandidateEvidenceView:
    profile = _require_active_profile(db, clerk_id)
    ev = db.get(CandidateEvidence, evidence_id)
    if ev is None or ev.profile_id != profile.id:
        raise HTTPException(404, "Candidate evidence item not found.")

    for field, value in patch.model_dump(exclude_unset=True).items():
        setattr(ev, field, value)
    if patch.title is not None:
        ev.canonical_key = patch.title.strip().lower()
    ev.source_type = "user_confirmed" if ev.confirmed else ev.source_type
    repo.mark_recommendations_stale(db, profile.id)
    db.flush()
    _ensure_context_version(db, profile)
    return CandidateEvidenceView(
        id=ev.id,
        category=ev.category,
        title=ev.title,
        canonical_key=ev.canonical_key,
        detail=ev.detail,
        years=ev.years,
        source_type=ev.source_type,
        evidence_ref=ev.evidence_ref,
        confirmed=ev.confirmed,
        removed=ev.removed,
    )


def _extract_context_lists(
    evidence_rows: list[CandidateEvidence],
) -> tuple[list[str], float | None, list[str], list[str], list[str], set[str]]:
    skills = [ev.title for ev in evidence_rows if ev.category == "skill"]
    years_list = [ev.years for ev in evidence_rows if ev.years is not None]
    years_exp = max(years_list) if years_list else None
    roles = [ev.title for ev in evidence_rows if ev.category == "experience"]
    education = [ev.title for ev in evidence_rows if ev.category == "education"]
    projects = [ev.title for ev in evidence_rows if ev.category == "project"]
    refs = {ev.evidence_ref for ev in evidence_rows if ev.evidence_ref}
    return skills, years_exp, roles, education, projects, refs


def run_matching_for_user(
    db: Session,
    clerk_id: str,
    *,
    use_ai: bool = False,
    top_ai_limit: int = 5,
    max_jobs: int = 200,
) -> MatchingRunView:
    """Execute the 5-stage matching pipeline and persist evaluations & recommendations."""
    started = time.perf_counter()
    profile = _require_active_profile(db, clerk_id)
    ctx = _ensure_context_version(db, profile)
    prefs = repo.get_or_create_preferences(db, profile)
    evidence_rows = repo.list_evidence(db, profile.id)
    cand_skills, cand_years, cand_roles, cand_edu, cand_projects, valid_refs = (
        _extract_context_lists(evidence_rows)
    )
    feedback_map = repo.get_feedback_map(db, profile.id)

    run = MatchingRun(profile_id=profile.id, context_version_id=ctx.id, status="running")
    db.add(run)
    db.flush()

    jobs = repo.list_active_jobs(db, limit=max_jobs)
    cand_emb = repo.get_candidate_embedding(db, profile.id)

    # Stage 3: Hybrid retrieval ordering (keyword overlap + pgvector cosine -> RRF)
    cand_tokens = {t.lower() for t in [*cand_skills, *(prefs.target_roles or [])]}
    kw_ranked = sorted(
        jobs,
        key=lambda j: sum(
            1 for tok in cand_tokens if tok in j.title.lower() or tok in j.description_text.lower()
        ),
        reverse=True,
    )
    ranked_lists: list[list[str]] = [[str(j.id) for j in kw_ranked]]
    semantic_scores: dict[UUID, float] = {}
    if cand_emb is not None:
        semantic_scores = repo.get_pgvector_similarity_scores(
            db, cand_emb.embedding, [j.id for j in jobs]
        )
        if not semantic_scores:
            job_embs = repo.get_job_embeddings_map(db, [j.id for j in jobs])
            for j in jobs:
                je = job_embs.get(j.id)
                if je is not None:
                    semantic_scores[j.id] = cosine_similarity(cand_emb.embedding, je.embedding)
        if semantic_scores:
            vec_ranked = sorted(jobs, key=lambda j: semantic_scores.get(j.id, 0.0), reverse=True)
            ranked_lists.append([str(j.id) for j in vec_ranked])

    rrf_scores = reciprocal_rank_fusion(ranked_lists)
    shortlisted = sorted(jobs, key=lambda j: rrf_scores.get(str(j.id), 0.0), reverse=True)[:50]

    evaluations_to_persist: list[tuple[Job, MatchEvaluation]] = []
    ai_used = False

    for idx, job in enumerate(shortlisted):
        cached = repo.get_cached_evaluation(
            db,
            profile_id=profile.id,
            context_version_id=ctx.id,
            job_id=job.id,
            job_content_hash=job.content_hash,
            policy_version=SCORING_POLICY_VERSION,
            prompt_version=MATCH_PROMPT_VERSION,
        )
        if cached is not None:
            evaluations_to_persist.append((job, cached))
            continue

        elig = evaluate_eligibility(job=job, prefs=prefs, candidate_years_exp=cand_years)
        det = score_candidate_job(
            job=job,
            candidate_skills=cand_skills,
            candidate_years_exp=cand_years,
            candidate_roles=cand_roles,
            candidate_education=cand_edu,
            candidate_projects=cand_projects,
            prefs=prefs,
            feedback_boost=feedback_map.get(job.id, 0.0),
        )
        sem = semantic_scores.get(job.id)
        overall = (
            round(0.85 * det.overall_score + 0.15 * sem, 4) if sem is not None else det.overall_score
        )
        if elig.status == "ineligible":
            overall = round(min(overall, 0.35), 4)

        ai_summary = None
        eval_mode = "deterministic"
        evidence_refs = sorted(valid_refs)
        if use_ai and idx < top_ai_limit and elig.status != "ineligible":
            ai_out = evaluate_match_with_ai(
                candidate_context=ctx.context_payload,
                job=job,
                valid_evidence_refs=valid_refs,
            )
            if ai_out is not None:
                ai_summary = ai_out.assessment_summary
                evidence_refs = ai_out.evidence_refs or evidence_refs
                eval_mode = "hybrid_ai"
                ai_used = True

        ev = MatchEvaluation(
            profile_id=profile.id,
            context_version_id=ctx.id,
            job_id=job.id,
            job_content_hash=job.content_hash,
            policy_version=SCORING_POLICY_VERSION,
            prompt_version=MATCH_PROMPT_VERSION,
            taxonomy_version=TAXONOMY_VERSION,
            embedding_model=cand_emb.model if cand_emb else None,
            eligibility_status=elig.status,
            eligibility_reasons=elig.reasons,
            deterministic_score=det.overall_score,
            semantic_score=sem,
            overall_score=overall,
            evidence_confidence=det.evidence_confidence,
            dimension_scores=det.dimension_scores,
            matched_requirements=det.matched_requirements,
            skill_gaps=det.skill_gaps,
            unknown_requirements=det.unknown_requirements,
            ai_summary=ai_summary,
            evidence_refs=evidence_refs,
            evaluation_mode=eval_mode,
        )
        db.add(ev)
        db.flush()
        evaluations_to_persist.append((job, ev))

    written = 0
    for job, ev in evaluations_to_persist:
        existing_rec = db.scalar(
            select(Recommendation).where(
                Recommendation.profile_id == profile.id, Recommendation.job_id == job.id
            )
        )
        bucket = (
            "best_match"
            if ev.overall_score >= 0.65 and ev.eligibility_status == "eligible"
            else ("remote" if job.remote_type == "remote" else "recommended")
        )
        reasons = list(ev.matched_requirements[:3] or ev.eligibility_reasons[:2])
        if existing_rec is not None:
            existing_rec.evaluation_id = ev.id
            existing_rec.rank_score = ev.overall_score
            existing_rec.bucket = bucket
            existing_rec.reasons = reasons
            existing_rec.stale = False
            if job.status != "active":
                existing_rec.status = "unavailable"
        else:
            db.add(
                Recommendation(
                    profile_id=profile.id,
                    job_id=job.id,
                    evaluation_id=ev.id,
                    rank_score=ev.overall_score,
                    bucket=bucket,
                    status="active" if job.status == "active" else "unavailable",
                    reasons=reasons,
                    stale=False,
                )
            )
        written += 1

    run.status = "completed"
    run.candidates_evaluated = len(shortlisted)
    run.recommendations_written = written
    run.ai_used = ai_used
    run.duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
    run.finished_at = datetime.now(UTC)
    db.flush()

    return MatchingRunView(
        id=run.id,
        status=run.status,
        candidates_evaluated=run.candidates_evaluated,
        recommendations_written=run.recommendations_written,
        ai_used=run.ai_used,
        duration_ms=run.duration_ms,
        error_message=run.error_message,
    )


def get_recommendations_feed(
    db: Session,
    clerk_id: str,
    *,
    bucket: str | None = None,
    status: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> RecommendationFeedResponse:
    profile = _require_active_profile(db, clerk_id)
    ctx = repo.get_latest_context_version(db, profile.id)
    rows = repo.list_recommendations_with_jobs(db, profile_id=profile.id, bucket=bucket, status=status)

    if q and q.strip():
        needle = q.strip().lower()
        rows = [
            row
            for row in rows
            if needle in row[1].title.lower()
            or needle in row[1].company_name.lower()
            or any(needle in s.lower() for s in (row[1].skills or []))
        ]

    stale_count = sum(1 for r, _, _ in rows if r.stale)
    total = len(rows)
    start = (page - 1) * page_size
    sliced = rows[start : start + page_size]

    return RecommendationFeedResponse(
        items=[
            RecommendationItemView(
                job_id=job.id,
                title=job.title,
                company_name=job.company_name,
                canonical_url=job.canonical_url,
                location_raw=job.location_raw,
                region=job.region,
                remote_type=job.remote_type,
                posted_at=job.posted_at,
                rank_score=rec.rank_score,
                eligibility_status=ev.eligibility_status,
                evidence_confidence=ev.evidence_confidence,
                bucket=rec.bucket,
                status=rec.status,
                stale=rec.stale,
                reasons=list(rec.reasons or []),
                skills=list(job.skills or []),
                skill_gaps=list(ev.skill_gaps or []),
            )
            for rec, job, ev in sliced
        ],
        total=total,
        page=page,
        page_size=page_size,
        context_version=ctx.version if ctx else None,
        stale_count=stale_count,
    )


def get_match_detail(
    db: Session, clerk_id: str, job_id: UUID, *, force_ai: bool = False
) -> MatchDetailView:
    profile = _require_active_profile(db, clerk_id)
    job = db.scalar(select(Job).where(Job.id == job_id, ~metadata_only_job()))
    if job is None:
        raise HTTPException(404, "Job not found.")
    ctx = _ensure_context_version(db, profile)
    prefs = repo.get_or_create_preferences(db, profile)
    evidence_rows = repo.list_evidence(db, profile.id)
    cand_skills, cand_years, cand_roles, cand_edu, cand_projects, valid_refs = (
        _extract_context_lists(evidence_rows)
    )

    ev = repo.get_cached_evaluation(
        db,
        profile_id=profile.id,
        context_version_id=ctx.id,
        job_id=job.id,
        job_content_hash=job.content_hash,
        policy_version=SCORING_POLICY_VERSION,
        prompt_version=MATCH_PROMPT_VERSION,
    )
    if ev is None or (force_ai and ev.evaluation_mode != "hybrid_ai"):
        elig = evaluate_eligibility(job=job, prefs=prefs, candidate_years_exp=cand_years)
        det = score_candidate_job(
            job=job,
            candidate_skills=cand_skills,
            candidate_years_exp=cand_years,
            candidate_roles=cand_roles,
            candidate_education=cand_edu,
            candidate_projects=cand_projects,
            prefs=prefs,
        )
        ai_out = (
            evaluate_match_with_ai(
                candidate_context=ctx.context_payload, job=job, valid_evidence_refs=valid_refs
            )
            if force_ai
            else None
        )
        if ev is None:
            ev = MatchEvaluation(
                profile_id=profile.id,
                context_version_id=ctx.id,
                job_id=job.id,
                job_content_hash=job.content_hash,
                policy_version=SCORING_POLICY_VERSION,
                prompt_version=MATCH_PROMPT_VERSION,
                taxonomy_version=TAXONOMY_VERSION,
                eligibility_status=elig.status,
                eligibility_reasons=elig.reasons,
                deterministic_score=det.overall_score,
                semantic_score=None,
                overall_score=det.overall_score,
                evidence_confidence=det.evidence_confidence,
                dimension_scores=det.dimension_scores,
                matched_requirements=det.matched_requirements,
                skill_gaps=det.skill_gaps,
                unknown_requirements=det.unknown_requirements,
                ai_summary=ai_out.assessment_summary if ai_out else None,
                evidence_refs=ai_out.evidence_refs if ai_out else sorted(valid_refs),
                evaluation_mode="hybrid_ai" if ai_out else "deterministic",
            )
            db.add(ev)
        elif ai_out is not None:
            ev.ai_summary = ai_out.assessment_summary
            ev.evidence_refs = ai_out.evidence_refs or sorted(valid_refs)
            ev.evaluation_mode = "hybrid_ai"
        db.flush()

    return MatchDetailView(
        job_id=job.id,
        title=job.title,
        company_name=job.company_name,
        canonical_url=job.canonical_url,
        location_raw=job.location_raw,
        remote_type=job.remote_type,
        description_text=job.description_text,
        overall_score=ev.overall_score,
        deterministic_score=ev.deterministic_score,
        semantic_score=ev.semantic_score,
        eligibility_status=ev.eligibility_status,
        eligibility_reasons=list(ev.eligibility_reasons or []),
        evidence_confidence=ev.evidence_confidence,
        dimension_scores=dict(ev.dimension_scores or {}),
        matched_requirements=list(ev.matched_requirements or []),
        skill_gaps=list(ev.skill_gaps or []),
        unknown_requirements=list(ev.unknown_requirements or []),
        ai_summary=ev.ai_summary,
        evidence_refs=list(ev.evidence_refs or []),
        evaluation_mode=ev.evaluation_mode,
    )


def submit_feedback(db: Session, clerk_id: str, payload: FeedbackCreate) -> dict:
    profile = _require_active_profile(db, clerk_id)
    job = db.scalar(select(Job).where(Job.id == payload.job_id, ~metadata_only_job()))
    if job is None:
        raise HTTPException(404, "Job not found.")

    db.add(
        RecommendationFeedback(
            profile_id=profile.id,
            job_id=payload.job_id,
            action=payload.action,
            rating=payload.rating,
            note=payload.note,
        )
    )
    rec = db.scalar(
        select(Recommendation).where(
            Recommendation.profile_id == profile.id, Recommendation.job_id == payload.job_id
        )
    )
    if rec is not None:
        if payload.action == "save":
            rec.status = "saved"
        elif payload.action == "dismiss":
            rec.status = "dismissed"
        elif payload.action == "unsave":
            rec.status = "active"
    db.flush()
    return {"status": "recorded", "action": payload.action, "job_id": str(payload.job_id)}


def get_skill_gaps(db: Session, clerk_id: str) -> list[SkillGapItem]:
    profile = _require_active_profile(db, clerk_id)
    rows = repo.list_recommendations_with_jobs(db, profile_id=profile.id)
    counter: Counter[str] = Counter()
    for _, _, ev in rows:
        for gap in ev.skill_gaps or []:
            counter[gap] += 1
    return [SkillGapItem(skill=skill, demand_count=count) for skill, count in counter.most_common(15)]


def enqueue_refresh_run(db: Session, clerk_id: str) -> MatchingRunView:
    """Create a durable queued MatchingRun + OutboxEvent for async worker processing."""
    profile = _require_active_profile(db, clerk_id)
    ctx = _ensure_context_version(db, profile)
    run = MatchingRun(profile_id=profile.id, context_version_id=ctx.id, status="queued")
    db.add(run)
    db.flush()
    db.add(
        OutboxEvent(
            aggregate_type="matching_run",
            aggregate_id=str(run.id),
            event_type="matching.refresh",
            payload={"run_id": str(run.id), "clerk_id": clerk_id},
            idempotency_key=f"matching.refresh:{run.id}",
        )
    )
    db.flush()
    return MatchingRunView(
        id=run.id,
        status=run.status,
        candidates_evaluated=0,
        recommendations_written=0,
        ai_used=False,
        duration_ms=None,
        error_message=None,
    )
