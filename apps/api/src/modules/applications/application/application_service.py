"""Application service for Preparation, Screening Answers, Approval, and Isolated Submission."""

from __future__ import annotations

import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from hirest_browser import (
    BrowserSafetyError,
    classify_ats_platform,
    execute_approved_submission,
    inspect_application_form,
    validate_destination_url,
)
from hiristai_database.application_models import (
    Application,
    ApplicationAnswer,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationEvent,
    ApplicationQuestion,
    ApplicationRun,
    ApplicationVersion,
    CandidateAnswerBank,
    SubmissionReceipt,
)
from hiristai_database.job_models import Job, metadata_only_job
from hiristai_database.models import Profile
from hiristai_database.resume_models import DocumentArtifact
from sqlalchemy import select
from sqlalchemy.orm import Session
from src.modules.applications.domain.answer_validation import resolve_question_answer
from src.modules.applications.domain.approval_policy import (
    compute_approval_hash,
    default_approval_expiry,
    is_approval_valid,
)
from src.modules.applications.domain.state_machine import assert_valid_transition
from src.modules.applications.infrastructure import repository as repo
from src.modules.applications.schemas import (
    AnswerBankItemView,
    AnswerBankPatchRequest,
    AnswersPatchRequest,
    ApplicationApprovalView,
    ApplicationCreate,
    ApplicationDocumentView,
    ApplicationEventView,
    ApplicationListItem,
    ApplicationQuestionView,
    ApplicationRunView,
    ApplicationView,
    ApproveRequest,
    SubmitRequest,
)
from src.modules.matching import repository as matching_repo
from src.modules.matching.service import _ensure_context_version
from src.modules.resumes.application.resume_service import read_artifact_bytes
from src.modules.resumes.facade import (
    get_approved_cover_letter,
    get_approved_resume_package,
)

logger = logging.getLogger(__name__)


def _optional_ai_gateway():
    """Return AIGateway when a provider key is configured, else None for deterministic fallback."""
    if not (os.getenv("GROQ_API_KEY") or os.getenv("GEMINI_API_KEY")):
        return None
    try:
        from hirest_ai import AIGateway

        return AIGateway.from_env(None)
    except Exception:
        return None


def _require_profile(db: Session, clerk_id: str) -> Profile:
    profile = repo.get_active_profile(db, clerk_id)
    if profile is None:
        raise HTTPException(404, "Candidate profile not found.")
    return profile


def _record_event(
    db: Session,
    *,
    app_id: UUID,
    from_status: str | None,
    to_status: str,
    actor: str = "system",
    detail: str = "",
) -> None:
    db.add(
        ApplicationEvent(
            application_id=app_id,
            from_status=from_status,
            to_status=to_status,
            actor=actor,
            detail=detail,
        )
    )


def _revoke_approvals(db: Session, app_id: UUID) -> None:
    now = datetime.now(UTC)
    for appr in repo.list_active_approvals(db, app_id):
        appr.revoked_at = now


def _to_view(db: Session, app: Application) -> ApplicationView:
    job = db.get(Job, app.job_id)
    ver = repo.get_version(db, app.current_version_id) if app.current_version_id else None
    q_rows = repo.list_questions_with_answers(db, ver.id) if ver else []
    docs = repo.list_documents(db, ver.id) if ver else []
    appr = repo.get_latest_approval(db, app.id, ver.id) if ver else None
    receipt = repo.get_receipt(db, app.id)

    return ApplicationView(
        id=app.id,
        job_id=app.job_id,
        job_title=job.title if job else "Role",
        company_name=job.company_name if job else "Employer",
        destination_url=app.destination_url,
        ats_platform=app.ats_platform,
        status=app.status,
        version_lock=app.version_lock,
        form_schema_hash=ver.form_schema_hash if ver else "",
        field_values=dict(ver.field_values_json or {}) if ver else {},
        questions=[
            ApplicationQuestionView(
                id=q.id,
                field_key=q.field_key,
                label=q.label,
                field_type=q.field_type,
                required=q.required,
                options=list(q.options_json or []),
                sensitive_category=q.sensitive_category,
                proposed_answer=ans.proposed_answer if ans else "",
                confirmed_answer=ans.confirmed_answer if ans else None,
                answer_source=ans.answer_source if ans else "unanswered",
                evidence_refs=list(ans.evidence_refs or []) if ans else [],
                confidence=ans.confidence if ans else 0.0,
                requires_confirmation=ans.requires_confirmation if ans else True,
                is_confirmed=ans.is_confirmed if ans else False,
            )
            for q, ans in q_rows
        ],
        documents=[
            ApplicationDocumentView(
                document_type=d.document_type,
                resume_version_id=d.resume_version_id,
                artifact_id=d.artifact_id,
                sha256_digest=d.sha256_digest,
            )
            for d in docs
        ],
        active_approval=(
            ApplicationApprovalView(
                id=appr.id,
                approval_hash=appr.approval_hash,
                declarations_accepted=appr.declarations_accepted,
                approved_at=appr.approved_at,
                expires_at=appr.expires_at,
                revoked_at=appr.revoked_at,
            )
            if appr and appr.revoked_at is None
            else None
        ),
        confirmation_url=receipt.confirmation_url if receipt else None,
        confirmation_text=receipt.confirmation_text if receipt else None,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


def create_application_draft(
    db: Session, clerk_id: str, payload: ApplicationCreate
) -> ApplicationView:
    profile = _require_profile(db, clerk_id)
    existing = repo.get_application_by_job(db, profile.id, payload.job_id)
    if existing is not None:
        return _to_view(db, existing)

    job = db.scalar(select(Job).where(Job.id == payload.job_id, ~metadata_only_job()))
    if job is None:
        raise HTTPException(404, "Target job not found.")

    dest_url = payload.destination_url or job.apply_url or job.canonical_url
    try:
        validate_destination_url(dest_url)
    except BrowserSafetyError as exc:
        raise HTTPException(422, str(exc)) from None

    ctx = _ensure_context_version(db, profile)
    app = Application(
        profile_id=profile.id,
        job_id=job.id,
        job_content_hash=job.content_hash,
        destination_url=dest_url,
        ats_platform=classify_ats_platform(dest_url),
        status="DRAFT",
        idempotency_key=f"app:{profile.id}:{job.id}",
    )
    db.add(app)
    db.flush()

    ver = ApplicationVersion(
        application_id=app.id,
        version_number=1,
        candidate_context_version_id=ctx.id,
        form_schema_hash="",
        field_values_json={},
    )
    db.add(ver)
    db.flush()
    app.current_version_id = ver.id

    # Attach approved resume package via TASK-07 facade if provided/available
    if payload.resume_id:
        pkg = get_approved_resume_package(
            db,
            profile_id=profile.id,
            resume_id=payload.resume_id,
            version_id=payload.resume_version_id,
        )
        if pkg is not None and pkg.artifacts:
            art = pkg.artifacts[0]
            db.add(
                ApplicationDocument(
                    application_version_id=ver.id,
                    document_type="resume",
                    resume_version_id=pkg.version_id,
                    artifact_id=art.artifact_id,
                    sha256_digest=art.sha256_digest,
                )
            )
    if payload.cover_letter_id:
        cl_ver = get_approved_cover_letter(
            db, profile_id=profile.id, cover_letter_id=payload.cover_letter_id
        )
        if cl_ver is not None:
            db.add(
                ApplicationDocument(
                    application_version_id=ver.id,
                    document_type="cover_letter",
                    resume_version_id=cl_ver.id,
                    artifact_id=None,
                    sha256_digest="",
                )
            )

    _record_event(db, app_id=app.id, from_status=None, to_status="DRAFT", actor=clerk_id, detail="Created application draft.")
    db.flush()
    return _to_view(db, app)


def list_applications(db: Session, clerk_id: str) -> list[ApplicationListItem]:
    profile = _require_profile(db, clerk_id)
    apps = repo.list_applications(db, profile.id)
    out: list[ApplicationListItem] = []
    for a in apps:
        job = db.get(Job, a.job_id)
        out.append(
            ApplicationListItem(
                id=a.id,
                job_id=a.job_id,
                job_title=job.title if job else "Role",
                company_name=job.company_name if job else "Employer",
                ats_platform=a.ats_platform,
                status=a.status,
                destination_url=a.destination_url,
                updated_at=a.updated_at,
            )
        )
    return out


def get_application(db: Session, clerk_id: str, app_id: UUID) -> ApplicationView:
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None:
        raise HTTPException(404, "Application not found.")
    return _to_view(db, app)


def prepare_application(
    db: Session, clerk_id: str, app_id: UUID, *, allow_localhost_test: bool | None = None
) -> tuple[ApplicationView, ApplicationRunView]:
    """Run read-only form inspection & 5-tier screening answer preparation."""
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None or app.current_version_id is None:
        raise HTTPException(404, "Application not found.")

    assert_valid_transition(app.status, "PREPARING")
    prev_status = app.status
    app.status = "PREPARING"
    _record_event(db, app_id=app.id, from_status=prev_status, to_status="PREPARING", actor=clerk_id, detail="Inspecting form read-only.")

    run = ApplicationRun(application_id=app.id, run_type="inspect", status="running")
    db.add(run)
    db.flush()

    inspection = inspect_application_form(
        app.destination_url, allow_localhost_test=allow_localhost_test
    )
    if inspection.blocker_code:
        run.status = "blocked"
        run.blocker_code = inspection.blocker_code
        run.error_message = inspection.error_message
        run.completed_at = datetime.now(UTC)
        app.status = "MANUAL_ACTION_REQUIRED"
        _record_event(
            db,
            app_id=app.id,
            from_status="PREPARING",
            to_status="MANUAL_ACTION_REQUIRED",
            detail=inspection.error_message or inspection.blocker_code,
        )
        db.flush()
        return _to_view(db, app), ApplicationRunView(
            id=run.id,
            run_type=run.run_type,
            status=run.status,
            blocker_code=run.blocker_code,
            error_message=run.error_message,
            duration_ms=run.duration_ms,
            started_at=run.started_at,
            completed_at=run.completed_at,
        )

    ver = repo.get_version(db, app.current_version_id)
    assert ver is not None
    ver.form_schema_hash = inspection.form_schema_hash
    app.ats_platform = inspection.ats_platform

    # Clear old questions on re-prepare
    for q, _ in repo.list_questions_with_answers(db, ver.id):
        db.delete(q)
    db.flush()

    bank = {b.canonical_key.lower(): b.answer_text for b in repo.list_answer_bank(db, profile.id)}
    ev_rows = matching_repo.list_evidence(db, profile.id)
    ev_skills = [e.title for e in ev_rows if e.category == "skill"]
    valid_refs = {e.evidence_ref for e in ev_rows if e.evidence_ref}

    field_values: dict[str, str] = {}
    needs_input = False
    for fld in inspection.fields:
        if fld.field_type == "file":
            continue
        q = ApplicationQuestion(
            application_version_id=ver.id,
            field_key=fld.field_key,
            label=fld.label,
            field_type=fld.field_type,
            required=fld.required,
            options_json=fld.options,
            sensitive_category=fld.sensitive_category,
        )
        db.add(q)
        db.flush()

        resolved = resolve_question_answer(
            field_key=fld.field_key,
            label=fld.label,
            sensitive_category=fld.sensitive_category,
            profile_email=profile.email,
            profile_prefs=profile.preferences or {},
            answer_bank=bank,
            evidence_skills=ev_skills,
            valid_refs=valid_refs,
        )
        is_conf = not resolved.requires_confirmation and bool(resolved.proposed_answer)
        if fld.required and not is_conf:
            needs_input = True
        if resolved.proposed_answer:
            field_values[fld.field_key] = resolved.proposed_answer

        db.add(
            ApplicationAnswer(
                question_id=q.id,
                proposed_answer=resolved.proposed_answer,
                confirmed_answer=resolved.proposed_answer if is_conf else None,
                answer_source=resolved.answer_source,
                evidence_refs=resolved.evidence_refs,
                confidence=resolved.confidence,
                requires_confirmation=resolved.requires_confirmation,
                is_confirmed=is_conf,
            )
        )

    ver.field_values_json = field_values
    _revoke_approvals(db, app.id)
    next_status = "NEEDS_INPUT" if needs_input else "AWAITING_APPROVAL"
    app.status = next_status
    run.status = "completed"
    run.completed_at = datetime.now(UTC)
    _record_event(
        db,
        app_id=app.id,
        from_status="PREPARING",
        to_status=next_status,
        detail=f"Discovered {len(inspection.fields)} fields on {inspection.ats_platform}.",
    )
    db.flush()
    return _to_view(db, app), ApplicationRunView(
        id=run.id,
        run_type=run.run_type,
        status=run.status,
        blocker_code=run.blocker_code,
        error_message=run.error_message,
        duration_ms=run.duration_ms,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


def patch_answers(
    db: Session, clerk_id: str, app_id: UUID, payload: AnswersPatchRequest
) -> ApplicationView:
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None or app.current_version_id is None:
        raise HTTPException(404, "Application not found.")
    if app.status in ("SUBMITTING", "SUBMITTED", "CANCELLED"):
        raise HTTPException(409, f"Cannot edit answers while application is {app.status}.")

    ver = repo.get_version(db, app.current_version_id)
    assert ver is not None
    q_map = {q.id: (q, ans) for q, ans in repo.list_questions_with_answers(db, ver.id)}
    field_vals = dict(ver.field_values_json or {})

    for item in payload.answers:
        pair = q_map.get(item.question_id)
        if pair is None:
            raise HTTPException(404, f"Question {item.question_id} not found.")
        q, ans = pair
        if ans is None:
            ans = ApplicationAnswer(question_id=q.id)
            db.add(ans)
        ans.confirmed_answer = item.confirmed_answer
        ans.answer_source = "candidate"
        ans.is_confirmed = True
        ans.requires_confirmation = False
        field_vals[q.field_key] = item.confirmed_answer

        if item.save_to_bank and item.confirmed_answer.strip():
            ckey = (item.canonical_key or q.field_key).strip().lower()
            upsert_answer_bank(
                db,
                clerk_id,
                AnswerBankPatchRequest(
                    canonical_key=ckey,
                    question_pattern=q.label,
                    answer_text=item.confirmed_answer,
                    consent_reusable=True,
                ),
            )

    ver.field_values_json = field_vals
    _revoke_approvals(db, app.id)

    # Check if all required questions are now confirmed
    all_confirmed = all(
        (ans is not None and ans.is_confirmed and bool((ans.confirmed_answer or "").strip()))
        for q, ans in repo.list_questions_with_answers(db, ver.id)
        if q.required
    )
    prev = app.status
    app.status = "AWAITING_APPROVAL" if all_confirmed else "NEEDS_INPUT"
    app.version_lock += 1
    _record_event(
        db,
        app_id=app.id,
        from_status=prev,
        to_status=app.status,
        actor=clerk_id,
        detail="Candidate updated answers (prior approvals invalidated).",
    )
    db.flush()
    return _to_view(db, app)


def approve_application(
    db: Session, clerk_id: str, app_id: UUID, payload: ApproveRequest
) -> ApplicationView:
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None or app.current_version_id is None:
        raise HTTPException(404, "Application not found.")
    if not payload.declarations_accepted:
        raise HTTPException(422, "Declarations must be explicitly accepted.")
    assert_valid_transition(app.status, "APPROVED")

    ver = repo.get_version(db, app.current_version_id)
    assert ver is not None
    q_rows = repo.list_questions_with_answers(db, ver.id)
    for q, ans in q_rows:
        if q.required and (ans is None or not ans.is_confirmed or not (ans.confirmed_answer or "").strip()):
            raise HTTPException(422, f"Required question '{q.label}' must be confirmed before approval.")

    answers_map = {
        q.field_key: (ans.confirmed_answer or "")
        for q, ans in q_rows
        if ans is not None and ans.is_confirmed
    }
    docs = repo.list_documents(db, ver.id)
    appr_hash = compute_approval_hash(
        profile_id=profile.id,
        job_id=app.job_id,
        destination_url=app.destination_url,
        form_schema_hash=ver.form_schema_hash,
        field_values=ver.field_values_json or {},
        answers=answers_map,
        artifact_hashes=[d.sha256_digest for d in docs],
    )
    _revoke_approvals(db, app.id)
    db.add(
        ApplicationApproval(
            application_id=app.id,
            application_version_id=ver.id,
            profile_id=profile.id,
            approval_hash=appr_hash,
            declarations_accepted=True,
            expires_at=default_approval_expiry(),
        )
    )
    prev = app.status
    app.status = "APPROVED"
    ver.is_locked = True
    _record_event(
        db,
        app_id=app.id,
        from_status=prev,
        to_status="APPROVED",
        actor=clerk_id,
        detail=f"Approved immutable application payload ({appr_hash[:12]}).",
    )
    db.flush()
    return _to_view(db, app)


def submit_application(
    db: Session,
    clerk_id: str,
    app_id: UUID,
    payload: SubmitRequest,
    *,
    allow_localhost_test: bool | None = None,
) -> tuple[ApplicationView, ApplicationRunView]:
    """Verify immutable approval and execute isolated Playwright submission."""
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None or app.current_version_id is None:
        raise HTTPException(404, "Application not found.")
    if app.status in ("SUBMITTED", "SUBMITTING", "SUBMISSION_UNCERTAIN"):
        raise HTTPException(409, f"Duplicate submission blocked; application is {app.status}.")
    assert_valid_transition(app.status, "SUBMITTING")

    ver = repo.get_version(db, app.current_version_id)
    assert ver is not None
    q_rows = repo.list_questions_with_answers(db, ver.id)
    answers_map = {
        q.field_key: (ans.confirmed_answer or "")
        for q, ans in q_rows
        if ans is not None and ans.is_confirmed
    }
    docs = repo.list_documents(db, ver.id)
    expected_hash = compute_approval_hash(
        profile_id=profile.id,
        job_id=app.job_id,
        destination_url=app.destination_url,
        form_schema_hash=ver.form_schema_hash,
        field_values=ver.field_values_json or {},
        answers=answers_map,
        artifact_hashes=[d.sha256_digest for d in docs],
    )
    appr = repo.get_latest_approval(db, app.id, ver.id)
    if not is_approval_valid(appr, expected_hash=expected_hash):
        app.status = "AWAITING_APPROVAL"
        _record_event(
            db,
            app_id=app.id,
            from_status="APPROVED",
            to_status="AWAITING_APPROVAL",
            detail="Approval missing, expired, or invalidated by changes.",
        )
        db.flush()
        raise HTTPException(409, "Valid candidate approval is required before submission.")

    app.status = "SUBMITTING"
    run = ApplicationRun(application_id=app.id, run_type="submit", status="running")
    db.add(run)
    db.flush()

    resume_tmp_path: str | None = None
    with tempfile.TemporaryDirectory() as tmp:
        resume_doc = next((d for d in docs if d.document_type == "resume" and d.artifact_id), None)
        if resume_doc is not None and resume_doc.artifact_id is not None:
            art = db.get(DocumentArtifact, resume_doc.artifact_id)
            if art is not None:
                raw = read_artifact_bytes(art)
                p = Path(tmp) / f"resume.{art.format}"
                p.write_bytes(raw)
                resume_tmp_path = str(p)

        res = execute_approved_submission(
            destination_url=app.destination_url,
            field_values=dict(ver.field_values_json or {}),
            answers=answers_map,
            resume_file_path=resume_tmp_path,
            dry_run=payload.dry_run,
            allow_localhost_test=allow_localhost_test,
            gateway=_optional_ai_gateway(),
        )

    run.duration_ms = res.duration_ms
    run.blocker_code = res.blocker_code
    run.error_message = res.error_message
    run.completed_at = datetime.now(UTC)

    if res.status == "DRY_RUN":
        run.status = "dry_run"
        app.status = "APPROVED"
        _record_event(db, app_id=app.id, from_status="SUBMITTING", to_status="APPROVED", detail="Dry-run completed safely.")
    elif res.status == "SUBMITTED":
        run.status = "completed"
        app.status = "SUBMITTED"
        db.add(
            SubmissionReceipt(
                application_id=app.id,
                run_id=run.id,
                confirmation_url=res.confirmation_url,
                confirmation_text=res.confirmation_text[:1000],
            )
        )
        _record_event(
            db,
            app_id=app.id,
            from_status="SUBMITTING",
            to_status="SUBMITTED",
            detail=(
                f"Verified submission confirmation ({res.execution_mode}, "
                f"steps={res.agent_steps}, tokens={res.tokens_used})."
            ),
        )
    elif res.status == "SUBMISSION_UNCERTAIN":
        run.status = "uncertain"
        app.status = "SUBMISSION_UNCERTAIN"
        _record_event(db, app_id=app.id, from_status="SUBMITTING", to_status="SUBMISSION_UNCERTAIN", detail=res.error_message or "Uncertain submission.")
    elif res.status == "MANUAL_ACTION_REQUIRED":
        run.status = "blocked"
        app.status = "MANUAL_ACTION_REQUIRED"
        _record_event(db, app_id=app.id, from_status="SUBMITTING", to_status="MANUAL_ACTION_REQUIRED", detail=res.error_message or "Manual action required.")
    else:
        run.status = "failed"
        app.status = "FAILED"
        _record_event(db, app_id=app.id, from_status="SUBMITTING", to_status="FAILED", detail=res.error_message or "Submission failed.")

    db.flush()
    return _to_view(db, app), ApplicationRunView(
        id=run.id,
        run_type=run.run_type,
        status=run.status,
        blocker_code=run.blocker_code,
        error_message=run.error_message,
        duration_ms=run.duration_ms,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


def cancel_application(db: Session, clerk_id: str, app_id: UUID) -> ApplicationView:
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None:
        raise HTTPException(404, "Application not found.")
    assert_valid_transition(app.status, "CANCELLED")
    prev = app.status
    app.status = "CANCELLED"
    _revoke_approvals(db, app.id)
    _record_event(db, app_id=app.id, from_status=prev, to_status="CANCELLED", actor=clerk_id, detail="Cancelled by candidate.")
    db.flush()
    return _to_view(db, app)


def list_events(db: Session, clerk_id: str, app_id: UUID) -> list[ApplicationEventView]:
    profile = _require_profile(db, clerk_id)
    app = repo.get_owned_application(db, app_id, profile.id)
    if app is None:
        raise HTTPException(404, "Application not found.")
    return [
        ApplicationEventView(
            id=e.id,
            from_status=e.from_status,
            to_status=e.to_status,
            actor=e.actor,
            detail=e.detail,
            created_at=e.created_at,
        )
        for e in repo.list_events(db, app.id)
    ]


def list_answer_bank(db: Session, clerk_id: str) -> list[AnswerBankItemView]:
    profile = _require_profile(db, clerk_id)
    return [
        AnswerBankItemView(
            id=b.id,
            canonical_key=b.canonical_key,
            question_pattern=b.question_pattern,
            answer_text=b.answer_text,
            consent_reusable=b.consent_reusable,
            updated_at=b.updated_at,
        )
        for b in repo.list_answer_bank(db, profile.id)
    ]


def upsert_answer_bank(
    db: Session, clerk_id: str, payload: AnswerBankPatchRequest
) -> AnswerBankItemView:
    profile = _require_profile(db, clerk_id)
    ckey = payload.canonical_key.strip().lower()
    existing = next((b for b in repo.list_answer_bank(db, profile.id) if b.canonical_key == ckey), None)
    if existing is None:
        existing = CandidateAnswerBank(
            profile_id=profile.id,
            canonical_key=ckey,
            question_pattern=payload.question_pattern,
            answer_text=payload.answer_text,
            consent_reusable=payload.consent_reusable,
        )
        db.add(existing)
    else:
        existing.question_pattern = payload.question_pattern
        existing.answer_text = payload.answer_text
        existing.consent_reusable = payload.consent_reusable
    db.flush()
    return AnswerBankItemView(
        id=existing.id,
        canonical_key=existing.canonical_key,
        question_pattern=existing.question_pattern,
        answer_text=existing.answer_text,
        consent_reusable=existing.consent_reusable,
        updated_at=existing.updated_at,
    )
