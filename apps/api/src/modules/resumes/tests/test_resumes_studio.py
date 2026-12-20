"""Comprehensive unit, grounding, security, export, and API tests for TASK-07."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

import hiristai_database.models  # noqa: F401
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hiristai_database.base import Base
from hiristai_database.job_models import Job
from hiristai_database.models import ParseStatus, Profile, ResumeParse, Upload
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.modules.resumes.domain.assessment import assess_resume_ats
from src.modules.resumes.domain.document import default_resume_content
from src.modules.resumes.domain.evidence_validator import validate_suggestions
from src.modules.resumes.router import router as resumes_router
from src.modules.user.auth import claims


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type, _compiler, **_kw):
    return "JSON"


@pytest.fixture()
def db_sessions():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def _make_client(db_sessions, clerk_id: str) -> TestClient:
    app = FastAPI()
    app.state.sessions = db_sessions
    app.include_router(resumes_router)
    app.dependency_overrides[claims] = lambda: {
        "sub": clerk_id,
        "sid": f"sess_{clerk_id}",
        "scope": ["user:request"],
    }
    return TestClient(app)


def test_evidence_validator_blocks_locked_sections_and_unsupported_claims() -> None:
    raw = [
        {
            "section_key": "education",
            "after_text": "PhD MIT",
            "rationale": "Upgrade degree",
            "evidence_refs": ["resume:1"],
        },
        {
            "section_key": "summary",
            "after_text": "15 years at NASA",
            "rationale": "Fabricated",
            "evidence_refs": ["fabricated:nasa"],
        },
        {
            "section_key": "summary",
            "after_text": "Python & FastAPI engineer.",
            "rationale": "Grounded",
            "evidence_refs": ["resume:1"],
        },
    ]
    out = validate_suggestions(
        raw, locked_sections={"education"}, valid_evidence_refs={"resume:1"}
    )
    assert len(out) == 1
    assert out[0].section_key == "summary"
    assert out[0].after_text == "Python & FastAPI engineer."


def test_ats_assessment_breakdown() -> None:
    content = default_resume_content(
        name="Alice",
        email="alice@example.com",
        headline="Senior Python Backend Engineer",
        summary="5 years building Python, FastAPI, PostgreSQL services.",
        skills=["Python", "FastAPI", "PostgreSQL"],
    )
    res = assess_resume_ats(
        content_json=content,
        job_title="Senior Python Backend Engineer",
        job_skills=["Python", "FastAPI", "Docker"],
        job_description="We need Python, FastAPI, PostgreSQL, and Docker.",
    )
    assert res.title_match == 1.0
    assert "Python" in res.matched_keywords
    assert "Docker" in res.missing_keywords
    assert 0.5 < res.overall_alignment <= 1.0


@pytest.mark.usefixtures("renderer_integration")
def test_resume_studio_lifecycle_concurrency_export_and_idor(db_sessions) -> None:
    with db_sessions.begin() as db:
        up_id = uuid.uuid4()
        p1 = Profile(
            clerk_id="user_a",
            email="alice@example.com",
            preferences={"full_name": "Alice", "target_roles": ["Backend Engineer"]},
            resume_id=up_id,
        )
        p2 = Profile(clerk_id="user_b", email="bob@example.com", preferences={})
        db.add_all([p1, p2])
        db.flush()

        db.add(
            Upload(
                id=up_id,
                profile_id=p1.id,
                filename="alice.pdf",
                digest=hashlib.sha256(b"alice").hexdigest(),
            )
        )
        db.flush()
        db.add(
            ResumeParse(
                upload_id=up_id,
                status=ParseStatus.PARSED,
                result={"content": "6 years Python FastAPI PostgreSQL Docker experience."},
            )
        )
        job = Job(
            id=uuid.uuid4(),
            canonical_url="https://example.com/job/1",
            title="Senior Python Backend Engineer",
            normalized_title="senior python backend engineer",
            company_name="AcmeAI",
            remote_type="remote",
            skills=["Python", "FastAPI", "PostgreSQL"],
            qualifications=[],
            description_text="Looking for Python FastAPI PostgreSQL backend engineer.",
            content_hash="hash1",
            fingerprint="fp1",
            status="active",
            first_seen_at=datetime.now(UTC),
            last_seen_at=datetime.now(UTC),
        )
        db.add(job)
        job_id = job.id

    client_a = _make_client(db_sessions, "user_a")
    client_b = _make_client(db_sessions, "user_b")

    # 1. Import Master Resume
    imp = client_a.post("/import")
    assert imp.status_code == 201
    resume = imp.json()
    rid = resume["id"]
    master_ver_id = resume["current_version_id"]
    assert resume["is_master"] is True
    assert resume["version_lock"] == 1

    # 2. Optimistic concurrency check
    bad_patch = client_a.patch(
        f"/{rid}", json={"title": "Updated", "expected_version_lock": 99}
    )
    assert bad_patch.status_code == 409

    ok_patch = client_a.patch(
        f"/{rid}", json={"template_id": "bronzor", "expected_version_lock": 1}
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["version_lock"] == 2

    # 3. Tailor deterministically (use_ai=false) -> review suggestion -> apply new version
    tailor = client_a.post(
        f"/{rid}/tailor?use_ai=false", json={"job_id": str(job_id)}
    )
    assert tailor.status_code == 200
    run_data = tailor.json()
    assert len(run_data["suggestions"]) >= 1
    sug_id = run_data["suggestions"][0]["id"]

    acc = client_a.patch(f"/suggestions/{sug_id}", json={"status": "accepted"})
    assert acc.status_code == 200
    assert acc.json()["status"] == "accepted"

    applied = client_a.post(f"/tailoring-runs/{run_data['id']}/apply?approve=true")
    assert applied.status_code == 200
    new_ver_id = applied.json()["current_version_id"]
    assert new_ver_id != master_ver_id

    # Master version remained untouched (is_approved=False, version 1)
    vers = client_a.get(f"/{rid}/versions").json()
    assert len(vers) >= 3
    assert any(v["id"] == master_ver_id and v["version_number"] == 1 for v in vers)

    # 4. ATS assessment
    assess = client_a.post(f"/{rid}/assess", json={"job_id": str(job_id)})
    assert assess.status_code == 200
    assert assess.json()["overall_alignment"] > 0.4

    # 5. Export DOCX & PDF + Download
    docx_art = client_a.post(f"/{rid}/export", json={"format": "docx"})
    assert docx_art.status_code == 200
    assert docx_art.json()["size_bytes"] > 1000
    dl = client_a.get(f"/artifacts/{docx_art.json()['id']}/download")
    assert dl.status_code == 200

    pdf_art = client_a.post(f"/{rid}/export", json={"format": "pdf"})
    assert pdf_art.status_code == 200
    assert pdf_art.json()["size_bytes"] > 100

    # 6. Cover Letter lifecycle
    cl = client_a.post(
        "/cover-letters",
        json={"title": "AcmeAI CL", "job_id": str(job_id), "resume_id": rid, "use_ai": False},
    )
    assert cl.status_code == 201
    cl_id = cl.json()["id"]
    cl_pdf = client_a.post(f"/cover-letters/{cl_id}/export")
    assert cl_pdf.status_code == 200

    # 7. TASK-08 facade returns approved package & blocks unowned access
    from src.modules.resumes.facade import (
        get_approved_cover_letter,
        get_approved_resume_package,
    )

    with db_sessions.begin() as db:
        pkg = get_approved_resume_package(db, profile_id=p1.id, resume_id=uuid.UUID(rid))
        assert pkg is not None
        assert pkg.version_id == uuid.UUID(new_ver_id)
        assert len(pkg.artifacts) >= 2
        assert get_approved_resume_package(db, profile_id=p2.id, resume_id=uuid.UUID(rid)) is None
        assert get_approved_cover_letter(db, profile_id=p1.id, cover_letter_id=uuid.UUID(cl_id)) is None

    # 8. IDOR isolation
    assert client_b.get(f"/{rid}").status_code == 404
    assert client_b.get(f"/artifacts/{docx_art.json()['id']}/download").status_code == 404
    assert client_b.get(f"/cover-letters/{cl_id}").status_code == 404
