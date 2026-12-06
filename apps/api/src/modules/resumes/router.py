"""Thin FastAPI router for Resume Studio & Intelligence (Gateway strips /api/v1/resumes)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from src.modules.resumes.application import resume_service as service
from src.modules.resumes.infrastructure import repository as repo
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
    TailorRequest,
)
from src.modules.user.auth import User

router = APIRouter()


@router.get("/templates", response_model=list[ResumeTemplateView])
def get_templates():
    return service.list_templates()


@router.get("/", response_model=list[ResumeListItem])
def list_resumes(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.list_resumes(db, user.user_id)


@router.post("/", response_model=ResumeView, status_code=201)
def create_resume(request: Request, payload: ResumeCreate, user: User):
    with request.app.state.sessions.begin() as db:
        return service.create_resume(db, user.user_id, payload)


@router.post("/import", response_model=ResumeView, status_code=201)
def import_master_resume(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.import_master_resume_from_context(db, user.user_id)


@router.get("/tailoring-runs/{run_id}", response_model=TailoringRunView)
def get_tailoring_run(request: Request, run_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_tailoring_run(db, user.user_id, run_id)


@router.post("/tailoring-runs/{run_id}/apply", response_model=ResumeView)
def apply_tailoring_run(
    request: Request, run_id: UUID, user: User, approve: bool = Query(default=False)
):
    with request.app.state.sessions.begin() as db:
        return service.apply_tailoring_run_to_new_version(db, user.user_id, run_id, approve=approve)


@router.patch("/suggestions/{suggestion_id}", response_model=SuggestionView)
def patch_suggestion(
    request: Request, suggestion_id: UUID, payload: SuggestionPatch, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.patch_suggestion(db, user.user_id, suggestion_id, payload)


@router.get("/artifacts/{artifact_id}/download")
def download_artifact(request: Request, artifact_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        profile = repo.get_active_profile(db, user.user_id)
        if profile is None:
            raise HTTPException(404, "Profile not found.")
        art = repo.get_owned_artifact(db, artifact_id, profile.id)
        if art is None:
            raise HTTPException(404, "Artifact not found.")
        raw = service.read_artifact_bytes(art)
        ctype = (
            "application/pdf"
            if art.format == "pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        return Response(
            content=raw,
            media_type=ctype,
            headers={"Content-Disposition": f'attachment; filename="hiristai-{art.document_type}.{art.format}"'},
        )


@router.post("/cover-letters", response_model=CoverLetterView, status_code=201)
def create_cover_letter(request: Request, payload: CoverLetterCreate, user: User):
    with request.app.state.sessions.begin() as db:
        return service.create_cover_letter(db, user.user_id, payload)


@router.get("/cover-letters/{cl_id}", response_model=CoverLetterView)
def get_cover_letter(request: Request, cl_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_cover_letter(db, user.user_id, cl_id)


@router.patch("/cover-letters/{cl_id}", response_model=CoverLetterView)
def patch_cover_letter(
    request: Request, cl_id: UUID, payload: CoverLetterPatch, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.patch_cover_letter(db, user.user_id, cl_id, payload)


@router.post("/cover-letters/{cl_id}/export", response_model=DocumentArtifactView)
def export_cover_letter(request: Request, cl_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.export_cover_letter_pdf(db, user.user_id, cl_id)


@router.get("/{resume_id}", response_model=ResumeView)
def get_resume(request: Request, resume_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_resume(db, user.user_id, resume_id)


@router.patch("/{resume_id}", response_model=ResumeView)
def update_resume(request: Request, resume_id: UUID, payload: ResumeUpdate, user: User):
    with request.app.state.sessions.begin() as db:
        return service.update_resume(db, user.user_id, resume_id, payload)


@router.delete("/{resume_id}")
def delete_resume(request: Request, resume_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.delete_resume(db, user.user_id, resume_id)


@router.get("/{resume_id}/versions", response_model=list[ResumeVersionView])
def list_resume_versions(request: Request, resume_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.list_versions(db, user.user_id, resume_id)


@router.post("/{resume_id}/versions/{version_id}/restore", response_model=ResumeView)
def restore_resume_version(
    request: Request, resume_id: UUID, version_id: UUID, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.restore_version(db, user.user_id, resume_id, version_id)


@router.post("/{resume_id}/versions/{version_id}/approve", response_model=ResumeVersionView)
def approve_resume_version(
    request: Request, resume_id: UUID, version_id: UUID, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.approve_version(db, user.user_id, resume_id, version_id)


@router.post("/{resume_id}/tailor", response_model=TailoringRunView)
def tailor_resume(
    request: Request,
    resume_id: UUID,
    payload: TailorRequest,
    user: User,
    use_ai: bool = Query(default=True),
):
    with request.app.state.sessions.begin() as db:
        return service.run_tailoring(
            db, user.user_id, resume_id, payload.job_id, use_ai=use_ai
        )


@router.post("/{resume_id}/assess", response_model=AssessmentView)
def assess_resume(
    request: Request, resume_id: UUID, payload: AssessRequest, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.run_assessment(db, user.user_id, resume_id, payload)


@router.post("/{resume_id}/export", response_model=DocumentArtifactView)
def export_resume(
    request: Request, resume_id: UUID, payload: ExportRequest, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.export_resume(db, user.user_id, resume_id, payload)
