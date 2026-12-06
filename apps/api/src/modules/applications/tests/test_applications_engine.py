"""Comprehensive functional, state-machine, approval, browser-Playwright, SSRF, and IDOR tests for TASK-08."""

from __future__ import annotations

import hashlib
import threading
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import hiristai_database.models  # noqa: F401
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from hirest_browser import BrowserSafetyError, validate_destination_url
from hiristai_database.base import Base
from hiristai_database.job_models import Job
from hiristai_database.models import Profile
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from src.modules.applications.application import application_service as svc
from src.modules.applications.router import router as applications_router
from src.modules.applications.schemas import (
    AnswerPatchItem,
    AnswersPatchRequest,
    ApplicationCreate,
    ApproveRequest,
    SubmitRequest,
)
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


@pytest.fixture()
def mock_ats_server():
    """Controlled local test ATS server (Greenhouse-like form + confirmation + CAPTCHA route)."""
    submitted_payloads: list[bytes] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path == "/captcha":
                body = b"<html><body><h1>Verify you are human</h1><div class='g-recaptcha'></div></body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/confirmation":
                body = b"<html><body><h1>Thank you! Application received.</h1></body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(body)
                return
            body = b"""
            <html><body>
              <h1>Apply for Senior AI Engineer</h1>
              <form method="POST" action="/submit">
                <label for="first_name">First Name *</label>
                <input id="first_name" name="first_name" type="text" required />
                <label for="email">Email *</label>
                <input id="email" name="email" type="email" required />
                <label for="work_auth">Are you authorized to work? *</label>
                <input id="work_auth" name="work_auth" type="text" required />
                <input id="resume" name="resume" type="file" />
                <button type="submit">Submit application</button>
              </form>
            </body></html>
            """
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            submitted_payloads.append(self.rfile.read(length))
            self.send_response(302)
            self.send_header("Location", "/confirmation")
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", submitted_payloads
    finally:
        server.shutdown()


def _make_client(db_sessions, clerk_id: str) -> TestClient:
    app = FastAPI()
    app.state.sessions = db_sessions
    app.include_router(applications_router)
    app.dependency_overrides[claims] = lambda: {
        "sub": clerk_id,
        "sid": f"sess_{clerk_id}",
        "scope": ["user:request"],
    }
    return TestClient(app)


def test_ssrf_destination_blocks_private_and_metadata_urls() -> None:
    for bad in (
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8000/apply",
        "file:///etc/passwd",
        "https://user:pass@boards.greenhouse.io/acme/jobs/1",
    ):
        with pytest.raises(BrowserSafetyError):
            validate_destination_url(bad, allow_localhost_test=False)


def test_controlled_application_lifecycle_approval_dry_run_submit_and_idor(
    db_sessions, mock_ats_server
) -> None:
    base_url, submitted_payloads = mock_ats_server
    with db_sessions.begin() as db:
        p1 = Profile(
            clerk_id="user_a",
            email="alice@example.com",
            preferences={"full_name": "Alice Smith"},
        )
        p2 = Profile(clerk_id="user_b", email="bob@example.com", preferences={})
        j1 = Job(
            id=uuid.uuid4(),
            canonical_url=f"{base_url}/apply",
            apply_url=f"{base_url}/apply",
            title="Senior AI Engineer",
            normalized_title="senior ai engineer",
            company_name="TestCo",
            remote_type="remote",
            skills=["Python"],
            qualifications=[],
            description_text="Apply here",
            content_hash=hashlib.sha256(b"job1").hexdigest(),
            fingerprint="fp1",
            status="active",
            first_seen_at=datetime.now(UTC),
            last_seen_at=datetime.now(UTC),
        )
        j_cap = Job(
            id=uuid.uuid4(),
            canonical_url=f"{base_url}/captcha",
            apply_url=f"{base_url}/captcha",
            title="Gated Role",
            normalized_title="gated role",
            company_name="GateCo",
            remote_type="remote",
            skills=[],
            qualifications=[],
            description_text="Gated",
            content_hash=hashlib.sha256(b"job2").hexdigest(),
            fingerprint="fp2",
            status="active",
            first_seen_at=datetime.now(UTC),
            last_seen_at=datetime.now(UTC),
        )
        db.add_all([p1, p2, j1, j_cap])
        job_id = j1.id
        cap_job_id = j_cap.id

    with db_sessions.begin() as db:
        # 1. Create draft (with localhost test URL enabled via test env)
        import os

        os.environ["HIREST_ALLOW_LOCALHOST_TEST_FORMS"] = "1"
        draft = svc.create_application_draft(
            db, "user_a", ApplicationCreate(job_id=job_id)
        )
        assert draft.status == "DRAFT"

        # 2. Read-only form inspection -> NEEDS_INPUT (because work_auth is sensitive)
        prep, run1 = svc.prepare_application(
            db, "user_a", draft.id, allow_localhost_test=True
        )
        assert run1.status == "completed"
        assert prep.status == "NEEDS_INPUT"
        assert len(submitted_payloads) == 0  # Pre-approval zero transmission!

        # 3. Unapproved submission MUST fail
        with pytest.raises(HTTPException):
            svc.submit_application(
                db, "user_a", draft.id, SubmitRequest(dry_run=False), allow_localhost_test=True
            )

        # 4. Confirm work_auth answer & save to reusable Answer Bank
        work_q = next(q for q in prep.questions if q.field_key == "work_auth")
        patched = svc.patch_answers(
            db,
            "user_a",
            draft.id,
            AnswersPatchRequest(
                answers=[
                    AnswerPatchItem(
                        question_id=work_q.id,
                        confirmed_answer="Yes",
                        save_to_bank=True,
                        canonical_key="work_authorization",
                    )
                ]
            ),
        )
        assert patched.status == "AWAITING_APPROVAL"

        # 5. Approve immutable application payload
        approved = svc.approve_application(
            db, "user_a", draft.id, ApproveRequest(declarations_accepted=True)
        )
        assert approved.status == "APPROVED"
        assert approved.active_approval is not None

        # 6. Dry-run executes without clicking submit
        dry_view, dry_run = svc.submit_application(
            db, "user_a", draft.id, SubmitRequest(dry_run=True), allow_localhost_test=True
        )
        assert dry_run.status == "dry_run"
        assert dry_view.status == "APPROVED"
        assert len(submitted_payloads) == 0

        # 7. Real controlled submission -> SUBMITTED + receipt
        sub_view, sub_run = svc.submit_application(
            db, "user_a", draft.id, SubmitRequest(dry_run=False), allow_localhost_test=True
        )
        assert sub_run.status == "completed"
        assert sub_view.status == "SUBMITTED"
        assert sub_view.confirmation_url and "/confirmation" in sub_view.confirmation_url
        assert len(submitted_payloads) == 1

        # 8. Duplicate submission blocked
        with pytest.raises(HTTPException):
            svc.submit_application(
                db, "user_a", draft.id, SubmitRequest(dry_run=False), allow_localhost_test=True
            )

        # 9. CAPTCHA-gated form transitions to MANUAL_ACTION_REQUIRED without bypass
        cap_draft = svc.create_application_draft(
            db, "user_a", ApplicationCreate(job_id=cap_job_id)
        )
        cap_prep, cap_run = svc.prepare_application(
            db, "user_a", cap_draft.id, allow_localhost_test=True
        )
        assert cap_prep.status == "MANUAL_ACTION_REQUIRED"
        assert cap_run.blocker_code == "captcha"

    # 10. IDOR check via API
    client_b = _make_client(db_sessions, "user_b")
    assert client_b.get(f"/applications/{draft.id}").status_code == 404
    assert client_b.post(f"/applications/{draft.id}/cancel").status_code == 404
