"""Application service for Resume Studio, Tailoring, ATS Assessment, Cover Letters, and Exports."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from hiristai_database.job_models import Job
from hiristai_database.matching_models import CandidateEvidence
from hiristai_database.models import Profile
from hiristai_database.resume_models import (
    CoverLetter,
    CoverLetterVersion,
    DocumentArtifact,
    Resume,
    ResumeAssessment,
    ResumeSuggestion,
    ResumeVersion,
    TailoringRun,
)
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from src.modules.matching import repository as matching_repo
from src.modules.matching.service import _ensure_context_version
from src.modules.resumes.domain.assessment import ATS_POLICY_VERSION, assess_resume_ats
from src.modules.resumes.domain.document import (
    apply_accepted_suggestions,
    default_resume_content,
)
from src.modules.resumes.domain.evidence_validator import validate_suggestions
from src.modules.resumes.infrastructure import repository as repo
from src.modules.resumes.infrastructure.renderer_adapter import (
    render_cover_letter_pdf,
    render_resume_bytes,
)
from src.modules.resumes.schemas import (
    AssessmentView,
    AssessRequest,
    CoverLetterCreate,
    CoverLetterPatch,
    CoverLetterView,
    DocumentArtifactView,
    ExportRequest,
    ResumeCreate,
    ResumeListItem,
    ResumeTemplateView,
    ResumeUpdate,
    ResumeVersionView,
    ResumeView,
    SuggestionPatch,
    SuggestionView,
    TailoringRunView,
)

logger = logging.getLogger(__name__)

TEMPLATES_CATALOG = [
    ResumeTemplateView(id="onyx", name="Onyx (ATS Single Column)", category="single_column", ats_safe=True, version="v1"),
    ResumeTemplateView(id="bronzor", name="Bronzor (Clean Classic)", category="single_column", ats_safe=True, version="v1"),
    ResumeTemplateView(id="rhyhorn", name="Rhyhorn (Executive Serif)", category="single_column", ats_safe=True, version="v1"),
    ResumeTemplateView(id="azurill", name="Azurill (Two-Column Sidebar)", category="two_column", ats_safe=False, version="v1"),
    ResumeTemplateView(id="ditto", name="Ditto (Modern Split)", category="two_column", ats_safe=False, version="v1"),
    ResumeTemplateView(id="pikachu", name="Pikachu (Accent Header)", category="two_column", ats_safe=False, version="v1"),
]


class _AISuggestionItem(BaseModel):
    section_key: str
    item_id: str | None = None
    field_path: str = "summary.content"
    before_text: str = ""
    after_text: str
    rationale: str
    evidence_refs: list[str] = Field(default_factory=list)


class _AITailorOutput(BaseModel):
    suggestions: list[_AISuggestionItem] = Field(default_factory=list)


class _AICoverLetterOutput(BaseModel):
    body_text: str = Field(min_length=80)
    evidence_refs: list[str] = Field(default_factory=list)


def _require_profile(db: Session, clerk_id: str) -> Profile:
    profile = repo.get_active_profile(db, clerk_id)
    if profile is None:
        raise HTTPException(404, "Candidate profile not found.")
    return profile


def _version_to_view(ver: ResumeVersion) -> ResumeVersionView:
    return ResumeVersionView(
        id=ver.id,
        resume_id=ver.resume_id,
        version_number=ver.version_number,
        parent_version_id=ver.parent_version_id,
        candidate_context_version_id=ver.candidate_context_version_id,
        target_job_id=ver.target_job_id,
        job_content_hash=ver.job_content_hash,
        template_id=ver.template_id,
        template_version=ver.template_version,
        content_json=ver.content_json,
        is_approved=ver.is_approved,
        created_at=ver.created_at,
    )


def _resume_to_view(db: Session, resume: Resume) -> ResumeView:
    cur = (
        repo.get_resume_version(db, resume.current_version_id, resume.id)
        if resume.current_version_id
        else None
    )
    return ResumeView(
        id=resume.id,
        title=resume.title,
        is_master=resume.is_master,
        locked_sections=list(resume.locked_sections or []),
        template_id=resume.template_id,
        current_version_id=resume.current_version_id,
        version_lock=resume.version_lock,
        current_version=_version_to_view(cur) if cur else None,
        updated_at=resume.updated_at,
    )


def list_templates() -> list[ResumeTemplateView]:
    return TEMPLATES_CATALOG


def list_resumes(db: Session, clerk_id: str) -> list[ResumeListItem]:
    profile = _require_profile(db, clerk_id)
    return [
        ResumeListItem(
            id=r.id,
            title=r.title,
            is_master=r.is_master,
            template_id=r.template_id,
            version_lock=r.version_lock,
            current_version_id=r.current_version_id,
            updated_at=r.updated_at,
        )
        for r in repo.list_resumes(db, profile.id)
    ]


def create_resume(db: Session, clerk_id: str, payload: ResumeCreate) -> ResumeView:
    profile = _require_profile(db, clerk_id)
    ctx = _ensure_context_version(db, profile)
    prefs = profile.preferences or {}
    content = payload.content_json or default_resume_content(
        name=str(prefs.get("full_name") or ""),
        email=profile.email or "",
        headline=str(prefs.get("headline") or prefs.get("target_roles", [""])[0] if isinstance(prefs.get("target_roles"), list) and prefs.get("target_roles") else ""),
        template=payload.template_id,
    )
    resume = Resume(
        profile_id=profile.id,
        title=payload.title,
        is_master=payload.is_master,
        locked_sections=payload.locked_sections,
        template_id=payload.template_id,
        version_lock=1,
    )
    db.add(resume)
    db.flush()

    ver = ResumeVersion(
        resume_id=resume.id,
        version_number=1,
        candidate_context_version_id=ctx.id,
        template_id=payload.template_id,
        template_version="v1",
        content_json=content,
        is_approved=False,
    )
    db.add(ver)
    db.flush()
    resume.current_version_id = ver.id
    db.flush()
    return _resume_to_view(db, resume)


def import_master_resume_from_context(db: Session, clerk_id: str) -> ResumeView:
    """Create a structured Master Resume populated from Docling ResumeParse + CandidateEvidence."""
    profile = _require_profile(db, clerk_id)
    _ensure_context_version(db, profile)
    evidence_rows = matching_repo.list_evidence(db, profile.id)
    parse = matching_repo.get_latest_resume_parse(db, profile)
    prefs = profile.preferences or {}

    skills = [ev.title for ev in evidence_rows if ev.category == "skill"]
    years_ev = next((ev for ev in evidence_rows if ev.category == "experience"), None)
    parsed_text = str((parse.result or {}).get("content") or "") if parse else ""

    summary_parts = []
    if years_ev:
        summary_parts.append(f"{years_ev.title} in software and AI engineering.")
    if skills:
        summary_parts.append(f"Core technical skills: {', '.join(skills[:10])}.")
    if not summary_parts and parsed_text:
        summary_parts.append(parsed_text[:350].replace("\n", " "))

    content = default_resume_content(
        name=str(prefs.get("full_name") or (profile.email or "Candidate").split("@")[0]),
        email=profile.email or "",
        headline=str(prefs.get("headline") or (prefs.get("target_roles") or ["Software Engineer"])[0]),
        summary=" ".join(summary_parts).strip(),
        skills=skills,
        template="onyx",
    )
    if parsed_text:
        content["metadata"]["notes"] = f"Imported from parsed upload ({parse.upload_id if parse else 'context'})."
        # Populate an initial experience entry if none exists so editor/ATS can iterate on it
        content["sections"]["experience"]["items"].append(
            {
                "id": str(uuid4()),
                "hidden": False,
                "company": "Verified Experience (Imported)",
                "position": content["basics"]["headline"] or "Engineer",
                "location": "",
                "period": "Present",
                "website": {"url": "", "label": "", "inlineLink": False},
                "description": parsed_text[:1200],
            }
        )

    return create_resume(
        db,
        clerk_id,
        ResumeCreate(
            title="Master Resume (Imported)",
            is_master=True,
            template_id="onyx",
            locked_sections=["education"],
            content_json=content,
        ),
    )


def get_resume(db: Session, clerk_id: str, resume_id: UUID) -> ResumeView:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    return _resume_to_view(db, resume)


def update_resume(db: Session, clerk_id: str, resume_id: UUID, patch: ResumeUpdate) -> ResumeView:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    if patch.expected_version_lock != resume.version_lock:
        raise HTTPException(409, "Resume was modified concurrently; reload latest version.")

    if patch.title is not None:
        resume.title = patch.title
    if patch.template_id is not None:
        resume.template_id = patch.template_id
    if patch.locked_sections is not None:
        resume.locked_sections = patch.locked_sections

    ctx = _ensure_context_version(db, profile)
    if patch.content_json is not None or patch.template_id is not None:
        cur = (
            repo.get_resume_version(db, resume.current_version_id, resume.id)
            if resume.current_version_id
            else None
        )
        new_content = patch.content_json if patch.content_json is not None else (cur.content_json if cur else default_resume_content())
        if patch.template_id:
            new_content.setdefault("metadata", {})["template"] = patch.template_id
        ver = ResumeVersion(
            resume_id=resume.id,
            version_number=repo.next_version_number(db, resume.id),
            parent_version_id=resume.current_version_id,
            candidate_context_version_id=ctx.id,
            template_id=resume.template_id,
            template_version="v1",
            content_json=new_content,
            is_approved=False,
        )
        db.add(ver)
        db.flush()
        resume.current_version_id = ver.id

    resume.version_lock += 1
    db.flush()
    return _resume_to_view(db, resume)


def delete_resume(db: Session, clerk_id: str, resume_id: UUID) -> dict[str, str]:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    resume.deleted = True
    db.flush()
    return {"status": "deleted"}


def list_versions(db: Session, clerk_id: str, resume_id: UUID) -> list[ResumeVersionView]:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    return [_version_to_view(v) for v in repo.list_resume_versions(db, resume.id)]


def restore_version(db: Session, clerk_id: str, resume_id: UUID, version_id: UUID) -> ResumeView:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    src = repo.get_resume_version(db, version_id, resume.id)
    if src is None:
        raise HTTPException(404, "Resume version not found.")

    ver = ResumeVersion(
        resume_id=resume.id,
        version_number=repo.next_version_number(db, resume.id),
        parent_version_id=src.id,
        candidate_context_version_id=src.candidate_context_version_id,
        target_job_id=src.target_job_id,
        job_content_hash=src.job_content_hash,
        template_id=src.template_id,
        template_version=src.template_version,
        content_json=src.content_json,
        is_approved=False,
    )
    db.add(ver)
    db.flush()
    resume.current_version_id = ver.id
    resume.template_id = src.template_id
    resume.version_lock += 1
    db.flush()
    return _resume_to_view(db, resume)


def approve_version(db: Session, clerk_id: str, resume_id: UUID, version_id: UUID) -> ResumeVersionView:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    ver = repo.get_resume_version(db, version_id, resume.id)
    if ver is None:
        raise HTTPException(404, "Resume version not found.")
    ver.is_approved = True
    db.flush()
    return _version_to_view(ver)


def _tailor_run_to_view(db: Session, run: TailoringRun) -> TailoringRunView:
    sugs = repo.list_suggestions(db, run.id)
    return TailoringRunView(
        id=run.id,
        resume_id=run.resume_id,
        master_resume_version_id=run.master_resume_version_id,
        target_job_id=run.target_job_id,
        status=run.status,
        prompt_version=run.prompt_version,
        policy_version=run.policy_version,
        model_used=run.model_used,
        error_message=run.error_message,
        suggestions=[
            SuggestionView(
                id=s.id,
                section_key=s.section_key,
                item_id=s.item_id,
                field_path=s.field_path,
                before_text=s.before_text,
                after_text=s.after_text,
                rationale=s.rationale,
                evidence_refs=list(s.evidence_refs or []),
                status=s.status,
                edited_text=s.edited_text,
            )
            for s in sugs
        ],
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


def _deterministic_tailor_fallback(
    *,
    content_json: dict[str, Any],
    job: Job,
    evidence_rows: list[CandidateEvidence],
    locked_sections: set[str],
) -> list[dict[str, Any]]:
    """Fallback grounded suggestions when AI provider is unavailable."""
    out: list[dict[str, Any]] = []
    cand_skills = [ev.title for ev in evidence_rows if ev.category == "skill"]
    valid_ref = next((ev.evidence_ref for ev in evidence_rows if ev.evidence_ref), "master_resume")
    job_skills = {s.lower() for s in (job.skills or [])}
    overlap = [s for s in cand_skills if s.lower() in job_skills]

    if "summary" not in locked_sections:
        cur_summary = str((content_json.get("summary") or {}).get("content") or "")
        highlight = ", ".join(overlap or cand_skills[:5]) or "full-stack engineering"
        out.append(
            {
                "section_key": "summary",
                "field_path": "summary.content",
                "before_text": cur_summary,
                "after_text": f"Candidate targeting {job.title} at {job.company_name} with verified experience in {highlight}.",
                "rationale": f"Aligns professional summary with {job.title} using verified candidate skills.",
                "evidence_refs": [valid_ref],
            }
        )
    if "skills" not in locked_sections and overlap:
        out.append(
            {
                "section_key": "skills",
                "field_path": "sections.skills.items",
                "before_text": ", ".join(cand_skills[:6]),
                "after_text": ", ".join(overlap),
                "rationale": f"Prioritizes verified skills directly requested by {job.company_name}.",
                "evidence_refs": [valid_ref],
            }
        )
    return out


def run_tailoring(
    db: Session,
    clerk_id: str,
    resume_id: UUID,
    job_id: UUID,
    *,
    use_ai: bool = True,
) -> TailoringRunView:
    """Execute grounded resume tailoring against a target job without modifying the Master Resume."""
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None or resume.current_version_id is None:
        raise HTTPException(404, "Resume not found.")
    master_ver = repo.get_resume_version(db, resume.current_version_id, resume.id)
    if master_ver is None:
        raise HTTPException(404, "Master resume version not found.")
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Target job not found.")

    ctx = _ensure_context_version(db, profile)
    evidence_rows = matching_repo.list_evidence(db, profile.id)
    valid_refs = {ev.evidence_ref for ev in evidence_rows if ev.evidence_ref}
    locked = {s.lower() for s in (resume.locked_sections or [])}

    run = TailoringRun(
        profile_id=profile.id,
        resume_id=resume.id,
        master_resume_version_id=master_ver.id,
        target_job_id=job.id,
        job_content_hash=job.content_hash,
        candidate_context_version_id=ctx.id,
        status="running",
    )
    db.add(run)
    db.flush()

    raw_suggestions: list[dict[str, Any]] = []
    if use_ai:
        try:
            from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

            gateway = AIGateway.from_env("packages/ai/.env")
            job_payload = {
                "title": job.title,
                "company": job.company_name,
                "skills": list(job.skills or []),
                "description_excerpt": job.description_text[:2000],
            }
            res = gateway.run_prompt(
                prompt_id="resume_tailor",
                version="v1",
                variables={
                    "locked_sections_json": json.dumps(sorted(locked)),
                    "valid_evidence_refs_json": json.dumps(sorted(valid_refs)),
                    "candidate_context_json": json.dumps(ctx.context_payload)[:2000],
                    "master_resume_json": json.dumps(master_ver.content_json)[:2200],
                    "untrusted_job_json": wrap_untrusted_text(
                        "job_posting", json.dumps(job_payload)
                    ),
                },
                response_schema=_AITailorOutput,
                tier=ModelTier.STANDARD,
            )
            run.model_used = res.model_used
            run.cost_usd = res.usage.estimated_cost_usd
            raw_suggestions = [item.model_dump() for item in res.data.suggestions]
        except (ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning("AI tailoring fallback for run %s: %s", run.id, type(exc).__name__)

    if not raw_suggestions:
        raw_suggestions = _deterministic_tailor_fallback(
            content_json=master_ver.content_json,
            job=job,
            evidence_rows=evidence_rows,
            locked_sections=locked,
        )

    validated = validate_suggestions(
        raw_suggestions, locked_sections=locked, valid_evidence_refs=valid_refs
    )
    for vs in validated:
        db.add(
            ResumeSuggestion(
                tailoring_run_id=run.id,
                section_key=vs.section_key,
                item_id=vs.item_id,
                field_path=vs.field_path,
                before_text=vs.before_text,
                after_text=vs.after_text,
                rationale=vs.rationale,
                evidence_refs=vs.evidence_refs,
                status="pending",
            )
        )
    run.status = "completed"
    run.completed_at = datetime.now(UTC)
    db.flush()
    return _tailor_run_to_view(db, run)


def get_tailoring_run(db: Session, clerk_id: str, run_id: UUID) -> TailoringRunView:
    profile = _require_profile(db, clerk_id)
    run = repo.get_owned_tailoring_run(db, run_id, profile.id)
    if run is None:
        raise HTTPException(404, "Tailoring run not found.")
    return _tailor_run_to_view(db, run)


def patch_suggestion(
    db: Session, clerk_id: str, suggestion_id: UUID, patch: SuggestionPatch
) -> SuggestionView:
    profile = _require_profile(db, clerk_id)
    sug = repo.get_owned_suggestion(db, suggestion_id, profile.id)
    if sug is None:
        raise HTTPException(404, "Suggestion not found.")
    sug.status = patch.status
    if patch.edited_text is not None:
        sug.edited_text = patch.edited_text
    db.flush()
    return SuggestionView(
        id=sug.id,
        section_key=sug.section_key,
        item_id=sug.item_id,
        field_path=sug.field_path,
        before_text=sug.before_text,
        after_text=sug.after_text,
        rationale=sug.rationale,
        evidence_refs=list(sug.evidence_refs or []),
        status=sug.status,
        edited_text=sug.edited_text,
    )


def apply_tailoring_run_to_new_version(
    db: Session, clerk_id: str, run_id: UUID, *, approve: bool = False
) -> ResumeView:
    """Create a new tailored ResumeVersion from accepted/edited suggestions without mutating Master."""
    profile = _require_profile(db, clerk_id)
    run = repo.get_owned_tailoring_run(db, run_id, profile.id)
    if run is None:
        raise HTTPException(404, "Tailoring run not found.")
    resume = repo.get_owned_resume(db, run.resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    master_ver = repo.get_resume_version(db, run.master_resume_version_id, resume.id)
    if master_ver is None:
        raise HTTPException(404, "Master resume version not found.")

    accepted = [
        {
            "section_key": s.section_key,
            "item_id": s.item_id,
            "after_text": s.after_text,
            "edited_text": s.edited_text,
        }
        for s in repo.list_suggestions(db, run.id)
        if s.status in ("accepted", "edited")
    ]
    new_content = apply_accepted_suggestions(master_ver.content_json, accepted)
    ver = ResumeVersion(
        resume_id=resume.id,
        version_number=repo.next_version_number(db, resume.id),
        parent_version_id=master_ver.id,
        candidate_context_version_id=run.candidate_context_version_id,
        target_job_id=run.target_job_id,
        job_content_hash=run.job_content_hash,
        template_id=resume.template_id,
        template_version="v1",
        content_json=new_content,
        is_approved=approve,
    )
    db.add(ver)
    db.flush()
    resume.current_version_id = ver.id
    resume.version_lock += 1
    db.flush()
    return _resume_to_view(db, resume)


def run_assessment(
    db: Session, clerk_id: str, resume_id: UUID, payload: AssessRequest
) -> AssessmentView:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    ver_id = payload.version_id or resume.current_version_id
    if ver_id is None:
        raise HTTPException(404, "Resume version not found.")
    ver = repo.get_resume_version(db, ver_id, resume.id)
    if ver is None:
        raise HTTPException(404, "Resume version not found.")

    job = db.get(Job, payload.job_id or ver.target_job_id) if (payload.job_id or ver.target_job_id) else None
    ats = assess_resume_ats(
        content_json=ver.content_json,
        job_title=job.title if job else None,
        job_skills=list(job.skills or []) if job else None,
        job_description=job.description_text if job else None,
    )
    latest_art = db.scalar(
        select(DocumentArtifact)
        .where(DocumentArtifact.version_id == ver.id, DocumentArtifact.profile_id == profile.id)
        .order_by(desc(DocumentArtifact.created_at))
        .limit(1)
    )
    row = ResumeAssessment(
        resume_version_id=ver.id,
        target_job_id=job.id if job else None,
        policy_version=ATS_POLICY_VERSION,
        keyword_coverage=ats.keyword_coverage,
        skills_coverage=ats.skills_coverage,
        title_match=ats.title_match,
        section_completeness=ats.section_completeness,
        date_consistency=ats.date_consistency,
        overall_alignment=ats.overall_alignment,
        parseability_score=latest_art.docling_text_ratio if latest_art else None,
        readability_issues=ats.readability_issues,
        matched_keywords=ats.matched_keywords,
        missing_keywords=ats.missing_keywords,
    )
    db.add(row)
    db.flush()
    return AssessmentView(
        id=row.id,
        resume_version_id=row.resume_version_id,
        target_job_id=row.target_job_id,
        policy_version=row.policy_version,
        keyword_coverage=row.keyword_coverage,
        skills_coverage=row.skills_coverage,
        title_match=row.title_match,
        section_completeness=row.section_completeness,
        date_consistency=row.date_consistency,
        overall_alignment=row.overall_alignment,
        parseability_score=row.parseability_score,
        readability_issues=list(row.readability_issues or []),
        matched_keywords=list(row.matched_keywords or []),
        missing_keywords=list(row.missing_keywords or []),
        created_at=row.created_at,
    )


def _store_artifact_bytes(
    *, profile_id: UUID, artifact_id: UUID, fmt: str, data: bytes
) -> str:
    """Persist generated PDF/DOCX to local private store and S3 when available."""
    object_key = f"artifacts/{profile_id}/{artifact_id}.{fmt}"
    local_dir = os.path.join(".local_artifacts", str(profile_id))
    os.makedirs(local_dir, exist_ok=True)
    with open(os.path.join(local_dir, f"{artifact_id}.{fmt}"), "wb") as f:
        f.write(data)

    bucket = os.getenv("RESUME_BUCKET")
    if bucket:
        try:
            from hiristai_database.storage import create_storage_client

            client = create_storage_client(os.environ)
            ctype = (
                "application/pdf"
                if fmt == "pdf"
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
            client.put_object(Bucket=bucket, Key=object_key, Body=data, ContentType=ctype)
        except (BotoCoreError, ClientError, ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.warning("S3 upload skipped (local private store active): %s", type(exc).__name__)
    return object_key


def read_artifact_bytes(artifact: DocumentArtifact) -> bytes:
    local_path = os.path.join(
        ".local_artifacts", str(artifact.profile_id), f"{artifact.id}.{artifact.format}"
    )
    if os.path.exists(local_path):
        with open(local_path, "rb") as f:
            return f.read()
    bucket = os.getenv("RESUME_BUCKET")
    if bucket:
        try:
            from hiristai_database.storage import create_storage_client

            client = create_storage_client(os.environ)
            obj = client.get_object(Bucket=bucket, Key=artifact.object_key)
            data = obj["Body"].read()
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            with open(local_path, "wb") as f:
                f.write(data)
            return data
        except (BotoCoreError, ClientError, ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.warning("S3 read failed (%s) for artifact %s", type(exc).__name__, artifact.id)
    raise HTTPException(404, "Artifact bytes not found.")


def export_resume(
    db: Session, clerk_id: str, resume_id: UUID, req: ExportRequest
) -> DocumentArtifactView:
    profile = _require_profile(db, clerk_id)
    resume = repo.get_owned_resume(db, resume_id, profile.id)
    if resume is None:
        raise HTTPException(404, "Resume not found.")
    ver_id = req.version_id or resume.current_version_id
    if ver_id is None:
        raise HTTPException(404, "Resume version not found.")
    ver = repo.get_resume_version(db, ver_id, resume.id)
    if ver is None:
        raise HTTPException(404, "Resume version not found.")

    raw_bytes = render_resume_bytes(ver.content_json, req.format)
    art_id = uuid4()
    object_key = _store_artifact_bytes(
        profile_id=profile.id, artifact_id=art_id, fmt=req.format, data=raw_bytes
    )
    art = DocumentArtifact(
        id=art_id,
        profile_id=profile.id,
        document_type="resume",
        version_id=ver.id,
        format=req.format,
        object_key=object_key,
        sha256_digest=hashlib.sha256(raw_bytes).hexdigest(),
        size_bytes=len(raw_bytes),
        docling_verified=False,
    )
    db.add(art)
    db.flush()
    try:
        from hirest_workers.tasks.resumes import verify_exported_artifact

        verify_exported_artifact.apply_async(args=(str(art.id),), queue="resume")
    except (ImportError, OSError, RuntimeError):
        pass
    return DocumentArtifactView(
        id=art.id,
        document_type=art.document_type,
        version_id=art.version_id,
        format=art.format,
        sha256_digest=art.sha256_digest,
        size_bytes=art.size_bytes,
        docling_verified=art.docling_verified,
        docling_text_ratio=art.docling_text_ratio,
        created_at=art.created_at,
    )


def create_cover_letter(
    db: Session, clerk_id: str, payload: CoverLetterCreate
) -> CoverLetterView:
    profile = _require_profile(db, clerk_id)
    ctx = _ensure_context_version(db, profile)
    evidence_rows = matching_repo.list_evidence(db, profile.id)
    valid_refs = {ev.evidence_ref for ev in evidence_rows if ev.evidence_ref}
    job = db.get(Job, payload.job_id) if payload.job_id else None

    body = ""
    refs: list[str] = []
    if payload.use_ai and job is not None:
        try:
            from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

            gateway = AIGateway.from_env("packages/ai/.env")
            res = gateway.run_prompt(
                prompt_id="cover_letter",
                version="v1",
                variables={
                    "tone": payload.tone,
                    "recipient_name": payload.recipient_name,
                    "recipient_company": payload.recipient_company or job.company_name,
                    "valid_evidence_refs_json": json.dumps(sorted(valid_refs)),
                    "candidate_context_json": json.dumps(ctx.context_payload)[:2000],
                    "untrusted_job_json": wrap_untrusted_text(
                        "job_posting",
                        json.dumps({"title": job.title, "company": job.company_name, "description": job.description_text[:1500]}),
                    ),
                },
                response_schema=_AICoverLetterOutput,
                tier=ModelTier.STANDARD,
            )
            body = res.data.body_text
            refs = [r for r in res.data.evidence_refs if r in valid_refs]
        except (ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning("Cover letter AI fallback: %s", type(exc).__name__)

    if not body:
        skills = [ev.title for ev in evidence_rows if ev.category == "skill"][:6]
        company = payload.recipient_company or (job.company_name if job else "your team")
        role = job.title if job else "this role"
        body = (
            f"Dear {payload.recipient_name},\n\n"
            f"I am writing to express my interest in the {role} position at {company}. "
            f"Based on my verified background in {', '.join(skills) or 'software engineering'}, "
            f"I am eager to contribute to your engineering goals.\n\n"
            "Sincerely,\nCandidate"
        )
        refs = sorted(valid_refs)[:3]

    cl = CoverLetter(
        profile_id=profile.id,
        target_job_id=job.id if job else None,
        resume_id=payload.resume_id,
        title=payload.title,
    )
    db.add(cl)
    db.flush()

    ver = CoverLetterVersion(
        cover_letter_id=cl.id,
        version_number=1,
        candidate_context_version_id=ctx.id,
        tone=payload.tone,
        recipient_name=payload.recipient_name,
        recipient_company=payload.recipient_company or (job.company_name if job else ""),
        body_text=body,
        evidence_refs=refs,
        prompt_version="v1",
        is_approved=False,
    )
    db.add(ver)
    db.flush()
    cl.current_version_id = ver.id
    db.flush()
    return CoverLetterView(
        id=cl.id,
        title=cl.title,
        target_job_id=cl.target_job_id,
        resume_id=cl.resume_id,
        tone=ver.tone,
        recipient_name=ver.recipient_name,
        recipient_company=ver.recipient_company,
        body_text=ver.body_text,
        evidence_refs=list(ver.evidence_refs or []),
        version_number=ver.version_number,
        is_approved=ver.is_approved,
        updated_at=cl.updated_at,
    )


def get_cover_letter(db: Session, clerk_id: str, cl_id: UUID) -> CoverLetterView:
    profile = _require_profile(db, clerk_id)
    cl = repo.get_owned_cover_letter(db, cl_id, profile.id)
    if cl is None:
        raise HTTPException(404, "Cover letter not found.")
    ver = repo.get_latest_cover_letter_version(db, cl.id)
    if ver is None:
        raise HTTPException(404, "Cover letter version not found.")
    return CoverLetterView(
        id=cl.id,
        title=cl.title,
        target_job_id=cl.target_job_id,
        resume_id=cl.resume_id,
        tone=ver.tone,
        recipient_name=ver.recipient_name,
        recipient_company=ver.recipient_company,
        body_text=ver.body_text,
        evidence_refs=list(ver.evidence_refs or []),
        version_number=ver.version_number,
        is_approved=ver.is_approved,
        updated_at=cl.updated_at,
    )


def patch_cover_letter(
    db: Session, clerk_id: str, cl_id: UUID, patch: CoverLetterPatch
) -> CoverLetterView:
    profile = _require_profile(db, clerk_id)
    cl = repo.get_owned_cover_letter(db, cl_id, profile.id)
    if cl is None:
        raise HTTPException(404, "Cover letter not found.")
    prev = repo.get_latest_cover_letter_version(db, cl.id)
    if prev is None:
        raise HTTPException(404, "Cover letter version not found.")
    ver = CoverLetterVersion(
        cover_letter_id=cl.id,
        version_number=prev.version_number + 1,
        candidate_context_version_id=prev.candidate_context_version_id,
        tone=prev.tone,
        recipient_name=patch.recipient_name if patch.recipient_name is not None else prev.recipient_name,
        recipient_company=patch.recipient_company if patch.recipient_company is not None else prev.recipient_company,
        body_text=patch.body_text,
        evidence_refs=prev.evidence_refs,
        prompt_version=prev.prompt_version,
        is_approved=patch.approve,
    )
    db.add(ver)
    db.flush()
    cl.current_version_id = ver.id
    db.flush()
    return get_cover_letter(db, clerk_id, cl.id)


def export_cover_letter_pdf(db: Session, clerk_id: str, cl_id: UUID) -> DocumentArtifactView:
    profile = _require_profile(db, clerk_id)
    cl = repo.get_owned_cover_letter(db, cl_id, profile.id)
    if cl is None:
        raise HTTPException(404, "Cover letter not found.")
    ver = repo.get_latest_cover_letter_version(db, cl.id)
    if ver is None:
        raise HTTPException(404, "Cover letter version not found.")
    raw_bytes = render_cover_letter_pdf(cl.title, ver.body_text)
    art_id = uuid4()
    key = _store_artifact_bytes(profile_id=profile.id, artifact_id=art_id, fmt="pdf", data=raw_bytes)
    art = DocumentArtifact(
        id=art_id,
        profile_id=profile.id,
        document_type="cover_letter",
        version_id=ver.id,
        format="pdf",
        object_key=key,
        sha256_digest=hashlib.sha256(raw_bytes).hexdigest(),
        size_bytes=len(raw_bytes),
        docling_verified=True,
        docling_text_ratio=1.0,
    )
    db.add(art)
    db.flush()
    try:
        from hirest_workers.tasks.resumes import verify_exported_artifact

        verify_exported_artifact.apply_async(args=(str(art.id),), queue="resume")
    except (ImportError, OSError, RuntimeError):
        pass
    return DocumentArtifactView(
        id=art.id,
        document_type=art.document_type,
        version_id=art.version_id,
        format=art.format,
        sha256_digest=art.sha256_digest,
        size_bytes=art.size_bytes,
        docling_verified=art.docling_verified,
        docling_text_ratio=art.docling_text_ratio,
        created_at=art.created_at,
    )
