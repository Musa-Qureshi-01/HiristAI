"""Comprehensive TASK-09B tests: Tracker, Interviews, Calendar, ICS, Adapters, MCP, IDOR, Latency."""

from __future__ import annotations

import json
import statistics
import time
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import hiristai_database.models  # noqa: F401
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hirest_integrations import CursorExpiredError
from hirest_integrations.calendar import GoogleCalendarAdapter, MicrosoftCalendarAdapter
from hirest_mcp import RecruitmentMCPTools
from hiristai_database.application_models import Application
from hiristai_database.base import Base
from hiristai_database.integration_models import (
    IntegrationConnection,
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from hiristai_database.job_models import Job
from hiristai_database.models import Profile
from hiristai_database.tracking_models import (
    ApplicationTrackingRecord,
    CareerEvent,
    InterviewRound,
)
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from src.modules.calendar.infrastructure.ics_exporter import (
    export_career_event_ics,
    parse_ics_invitation_safe,
)
from src.modules.calendar.router import router as calendar_router
from src.modules.interviews.router import router as interviews_router
from src.modules.tracking.application import tracking_service
from src.modules.tracking.router import router as tracking_router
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


def _seed_profile(db, clerk_id: str, email: str) -> Profile:
    p = Profile(
        clerk_id=clerk_id,
        email=email,
    )
    db.add(p)
    db.flush()
    return p


def _make_app(db_sessions, current_clerk: dict[str, str]) -> FastAPI:
    app = FastAPI()
    app.state.sessions = db_sessions
    app.include_router(tracking_router)
    app.include_router(interviews_router)
    app.include_router(calendar_router)

    def _override_claims():
        return {
            "sub": current_clerk["sub"],
            "email": current_clerk["email"],
            "sid": "sess_1",
            "scope": ["user:request"],
        }

    app.dependency_overrides[claims] = _override_claims
    return app


def test_task08_sync_including_uncertain_submission(db_sessions):
    current = {"sub": "user_09b_1", "email": "ada@example.com"}
    with db_sessions.begin() as db:
        prof = _seed_profile(db, current["sub"], current["email"])
        job1 = Job(
            company_name="Acme Corp",
            title="Senior Backend Engineer",
            normalized_title="senior backend engineer",
            canonical_url="https://boards.greenhouse.io/acme/jobs/1",
            location_raw="Remote",
            description_text="Build APIs",
            content_hash="hash-1",
            fingerprint="fp-1",
        )
        job2 = Job(
            company_name="Beta Labs",
            title="Staff Platform Engineer",
            normalized_title="staff platform engineer",
            canonical_url="https://jobs.lever.co/beta/2",
            location_raw="NYC",
            description_text="Platform",
            content_hash="hash-2",
            fingerprint="fp-2",
        )
        db.add_all([job1, job2])
        db.flush()
        db.add_all(
            [
                Application(
                    profile_id=prof.id,
                    job_id=job1.id,
                    job_content_hash="hash-1",
                    destination_url="https://boards.greenhouse.io/acme/jobs/1",
                    status="SUBMITTED",
                    idempotency_key="idem-1",
                ),
                Application(
                    profile_id=prof.id,
                    job_id=job2.id,
                    job_content_hash="hash-2",
                    destination_url="https://jobs.lever.co/beta/2",
                    status="SUBMISSION_UNCERTAIN",
                    idempotency_key="idem-2",
                ),
            ]
        )

    client = TestClient(_make_app(db_sessions, current))
    res = client.get("/tracker/applications")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 2

    uncertain = next(i for i in items if i["company_name"] == "Beta Labs")
    assert uncertain["is_uncertain_submission"] is True
    assert uncertain["needs_attention"] is True

    # Candidate confirms external submission
    patch_res = client.patch(
        f"/tracker/applications/{uncertain['id']}",
        json={"confirm_external_completion": True},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["is_uncertain_submission"] is False


def test_external_creation_duplicate_check_and_optimistic_transitions(db_sessions):
    current = {"sub": "user_09b_2", "email": "ada2@example.com"}
    with db_sessions.begin() as db:
        _seed_profile(db, current["sub"], current["email"])

    client = TestClient(_make_app(db_sessions, current))
    create_res = client.post(
        "/tracker/applications",
        json={
            "company_name": "Stripe",
            "job_title": "Infrastructure Engineer",
            "source_url": "https://stripe.com/jobs/1",
            "source_name": "Company Site",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["version_lock"] == 1
    assert created["outcome_stage"] == "APPLIED"

    # Duplicate rejected with 409
    dup_res = client.post(
        "/tracker/applications",
        json={"company_name": "Stripe", "job_title": "Infrastructure Engineer"},
    )
    assert dup_res.status_code == 409

    # Valid transition increments version_lock
    t1 = client.post(
        f"/tracker/applications/{created['id']}/transition",
        json={"to_stage": "INTERVIEW", "expected_version": 1},
    )
    assert t1.status_code == 200
    assert t1.json()["outcome_stage"] == "INTERVIEW"
    assert t1.json()["version_lock"] == 2

    # Stale expected_version returns 409
    stale = client.post(
        f"/tracker/applications/{created['id']}/transition",
        json={"to_stage": "OFFER", "expected_version": 1},
    )
    assert stale.status_code == 409

    # Move to OFFER -> ACCEPTED (terminal)
    t2 = client.post(
        f"/tracker/applications/{created['id']}/transition",
        json={"to_stage": "OFFER", "expected_version": 2},
    )
    assert t2.status_code == 200
    t3 = client.post(
        f"/tracker/applications/{created['id']}/transition",
        json={"to_stage": "ACCEPTED", "expected_version": 3},
    )
    assert t3.status_code == 200

    # Terminal outcome is protected from automatic email-driven regression
    from src.modules.tracking.domain.transition_policy import can_auto_transition

    allowed, _ = can_auto_transition("ACCEPTED", "UNDER_REVIEW")
    assert allowed is False


def test_response_intelligence_consume_linked_response_idempotent(db_sessions):
    with db_sessions.begin() as db:
        prof = _seed_profile(db, "user_09b_3", "ada3@example.com")
        job = Job(
            company_name="Databricks",
            title="ML Systems Engineer",
            normalized_title="ml systems engineer",
            canonical_url="https://boards.greenhouse.io/databricks/jobs/1",
            location_raw="Remote",
            description_text="ML infra",
            content_hash="hash-db-1",
            fingerprint="fp-db-1",
        )
        db.add(job)
        db.flush()
        app = Application(
            profile_id=prof.id,
            job_id=job.id,
            job_content_hash="hash-db-1",
            destination_url="https://boards.greenhouse.io/databricks/jobs/1",
            status="SUBMITTED",
            idempotency_key="idem-db-1",
        )
        db.add(app)
        db.flush()

        conn = IntegrationConnection(
            profile_id=prof.id,
            provider="google_gmail",
            external_account_id="acct-db",
            account_email="ada3@example.com",
            scopes_json=["https://www.googleapis.com/auth/gmail.readonly"],
            status="connected",
            health_status="healthy",
        )
        db.add(conn)
        db.flush()

        msg = RecruitmentMessage(
            connection_id=conn.id,
            profile_id=prof.id,
            provider_message_id="msg-iv-1",
            sender_email="recruiter@databricks.com",
            subject="Interview invitation for ML Systems Engineer",
            snippet="Let's schedule a technical screen",
            received_at=datetime.now(UTC),
        )
        db.add(msg)
        db.flush()

        cls_row = ResponseClassification(
            message_id=msg.id,
            profile_id=prof.id,
            category="interview_invite",
            employer_name="Databricks",
            job_title="ML Systems Engineer",
            confidence=0.95,
        )
        db.add(cls_row)
        db.flush()

        link = ResponseApplicationLink(
            classification_id=cls_row.id,
            application_id=app.id,
            profile_id=prof.id,
            confidence=0.95,
            link_source="deterministic",
            is_active=True,
        )
        db.add(link)
        db.flush()
        cls_id = cls_row.id
        app_id = app.id

    with db_sessions.begin() as db:
        status1 = tracking_service.consume_linked_response(db, classification_id=cls_id)
        assert status1 == "processed"
    with db_sessions.begin() as db:
        status2 = tracking_service.consume_linked_response(db, classification_id=cls_id)
        assert status2 == "already_processed"

    with db_sessions() as db:
        rec = db.scalar(
            select(ApplicationTrackingRecord).where(ApplicationTrackingRecord.application_id == app_id)
        )
        assert rec is not None
        assert rec.outcome_stage == "INTERVIEW"
        ivs = db.scalars(
            select(InterviewRound).where(InterviewRound.tracking_id == rec.id)
        ).all()
        assert len(ivs) == 1
        assert ivs[0].needs_confirmation is True
        evs = db.scalars(select(CareerEvent).where(CareerEvent.tracking_id == rec.id)).all()
        assert len(evs) == 1


def test_interviews_assessments_calendar_and_ics_roundtrip(db_sessions):
    current = {"sub": "user_09b_4", "email": "ada4@example.com"}
    with db_sessions.begin() as db:
        _seed_profile(db, current["sub"], current["email"])

    client = TestClient(_make_app(db_sessions, current))
    rec = client.post(
        "/tracker/applications",
        json={"company_name": "Anthropic", "job_title": "Research Engineer"},
    ).json()

    start_dt = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)
    end_dt = datetime(2026, 6, 15, 15, 0, tzinfo=UTC)
    iv_res = client.post(
        "/interviews",
        json={
            "tracking_id": rec["id"],
            "round_number": 1,
            "interview_type": "technical",
            "title": "Coding & Systems",
            "starts_at": start_dt.isoformat(),
            "ends_at": end_dt.isoformat(),
            "original_timezone": "America/New_York",
            "meeting_url": "https://meet.google.com/abc-defg-hij",
        },
    )
    assert iv_res.status_code == 201
    iv = iv_res.json()

    ass_res = client.post(
        "/interviews/assessments",
        json={
            "tracking_id": rec["id"],
            "title": "Take-home Distributed Queue",
            "deadline_at": (start_dt + timedelta(days=3)).isoformat(),
            "original_timezone": "America/New_York",
        },
    )
    assert ass_res.status_code == 201

    events_res = client.get("/calendar/events")
    assert events_res.status_code == 200
    events = events_res.json()
    assert len(events) >= 2

    iv_event = next(e for e in events if e["interview_id"] == iv["id"])
    ics_res = client.get(f"/calendar/events/{iv_event['id']}/export.ics")
    assert ics_res.status_code == 200
    assert "text/calendar" in ics_res.headers["content-type"]
    parsed = parse_ics_invitation_safe(ics_res.content)
    assert len(parsed) == 1
    assert parsed[0]["summary"] == "Coding & Systems"

    # Oversized ICS guard
    with pytest.raises(ValueError):
        parse_ics_invitation_safe(b"X" * 1024, max_bytes=100)

    # Direct exporter timezone check
    raw_ics = export_career_event_ics(
        event_id=uuid.uuid4(),
        title="DST Check",
        starts_at=start_dt,
        ends_at=end_dt,
        timezone_name="America/New_York",
    )
    assert b"BEGIN:VCALENDAR" in raw_ics
    assert b"DTSTART" in raw_ics


def test_calendar_adapters_sync_token_delta_and_approval_gate(db_sessions):
    # 1. Google Calendar adapter 410 syncToken expiry & insert
    g_adapter = GoogleCalendarAdapter()
    with patch("hirest_integrations.calendar.google_calendar.build") as mock_build:
        from googleapiclient.errors import HttpError

        mock_svc = MagicMock()
        mock_build.return_value = mock_svc
        resp_410 = MagicMock(status=410, reason="Gone")
        mock_svc.events.return_value.list.return_value.execute.side_effect = HttpError(
            resp_410, b"syncToken expired"
        )
        with pytest.raises(CursorExpiredError):
            g_adapter.sync_events(access_token="tok", sync_token="stale-sync-token")

        mock_svc.events.return_value.list.return_value.execute.side_effect = None
        mock_svc.events.return_value.insert.return_value.execute.return_value = {
            "id": "g-ev-1",
            "htmlLink": "https://calendar.google.com/event?eid=1",
            "etag": '"etag1"',
        }
        created = g_adapter.upsert_event(
            access_token="tok",
            client_event_id="ev-local-1",
            title="Interview",
            starts_at=datetime(2026, 6, 15, 14, 0, tzinfo=UTC),
            ends_at=datetime(2026, 6, 15, 15, 0, tzinfo=UTC),
        )
        assert created["external_event_id"] == "g-ev-1"

    # 2. Microsoft Calendar adapter 410 deltaLink expiry & Graph URL validation
    m_adapter = MicrosoftCalendarAdapter()
    with patch("hirest_integrations.calendar.microsoft_calendar.httpx.Client") as mock_client:
        mock_inst = MagicMock()
        mock_client.return_value.__enter__.return_value = mock_inst
        mock_inst.get.return_value = MagicMock(status_code=410)
        with pytest.raises(CursorExpiredError):
            m_adapter.sync_calendar_view(
                access_token="tok",
                start_iso="2026-06-01T00:00:00Z",
                end_iso="2026-06-30T00:00:00Z",
                delta_link="https://graph.microsoft.com/v1.0/me/calendarView/delta?$deltatoken=old",
            )

    from hirest_integrations import IntegrationAuthError

    with pytest.raises(IntegrationAuthError):
        m_adapter.sync_calendar_view(
            access_token="tok",
            start_iso="2026-06-01T00:00:00Z",
            end_iso="2026-06-30T00:00:00Z",
            delta_link="https://evil.example.com/steal-token",
        )

    # 3. Unapproved external write is rejected with 403
    current = {"sub": "user_09b_5", "email": "ada5@example.com"}
    with db_sessions.begin() as db:
        prof = _seed_profile(db, current["sub"], current["email"])
        conn = IntegrationConnection(
            profile_id=prof.id,
            provider="google_calendar",
            external_account_id="gcal-1",
            account_email="ada5@example.com",
            scopes_json=["https://www.googleapis.com/auth/calendar.app.created"],
            status="connected",
            health_status="healthy",
        )
        db.add(conn)
        db.flush()
        conn_id = str(conn.id)

    client = TestClient(_make_app(db_sessions, current))
    ev = client.post(
        "/calendar/events",
        json={
            "title": "Prep Block",
            "event_type": "prep",
            "starts_at": "2026-06-20T10:00:00Z",
            "ends_at": "2026-06-20T11:00:00Z",
        },
    ).json()
    sync_res = client.post(
        f"/calendar/events/{ev['id']}/sync",
        json={"connection_id": conn_id, "approved": False},
    )
    assert sync_res.status_code == 403


def test_mcp_tools_9b_and_idor_isolation(db_sessions):
    user_a = {"sub": "user_09b_a", "email": "a@example.com"}
    user_b = {"sub": "user_09b_b", "email": "b@example.com"}

    with db_sessions.begin() as db:
        _seed_profile(db, user_a["sub"], user_a["email"])
        _seed_profile(db, user_b["sub"], user_b["email"])

    client_a = TestClient(_make_app(db_sessions, user_a))
    rec_a = client_a.post(
        "/tracker/applications",
        json={"company_name": "Figma", "job_title": "Product Engineer"},
    ).json()
    iv_a = client_a.post(
        "/interviews",
        json={
            "tracking_id": rec_a["id"],
            "title": "Portfolio Review",
            "starts_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "ends_at": (datetime.now(UTC) + timedelta(days=1, hours=1)).isoformat(),
        },
    ).json()
    ass_a = client_a.post(
        "/interviews/assessments",
        json={
            "tracking_id": rec_a["id"],
            "title": "UI Exercise",
            "deadline_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        },
    ).json()
    ev_a = client_a.get("/calendar/events").json()[0]

    # IDOR checks: user B cannot access user A's tracker, interview, or calendar event
    client_b = TestClient(_make_app(db_sessions, user_b))
    assert client_b.get(f"/tracker/applications/{rec_a['id']}").status_code == 404
    assert (
        client_b.patch(f"/interviews/{iv_a['id']}", json={"title": "Hacked"}).status_code == 404
    )
    assert client_b.get(f"/calendar/events/{ev_a['id']}/export.ics").status_code == 404

    # MCP tools for user A vs user B
    mcp = RecruitmentMCPTools(db_sessions)

    assert len(mcp.list_tracked_applications(clerk_id=user_a["sub"])["items"]) == 1
    assert len(mcp.list_tracked_applications(clerk_id=user_b["sub"])["items"]) == 0
    assert mcp.get_application_outcome(clerk_id=user_a["sub"], tracking_id=rec_a["id"])["outcome_stage"] == "APPLIED"
    with pytest.raises(Exception):  # noqa: B017
        mcp.get_application_outcome(clerk_id=user_b["sub"], tracking_id=rec_a["id"])
    assert len(mcp.get_application_timeline(clerk_id=user_a["sub"], tracking_id=rec_a["id"])["timeline"]) >= 1
    assert len(mcp.list_upcoming_interviews(clerk_id=user_a["sub"])["items"]) == 1
    assert len(mcp.list_pending_assessments(clerk_id=user_a["sub"])["items"]) == 1
    assert len(mcp.list_career_events(clerk_id=user_a["sub"])["items"]) >= 1
    assert "connections" in mcp.get_calendar_connection_health(clerk_id=user_a["sub"])

    # Proposal tools create internal manual events (never external)
    prop_ev = mcp.propose_calendar_event(
        clerk_id=user_a["sub"],
        title="Mock Prep",
        starts_at="2026-07-01T10:00:00Z",
        ends_at="2026-07-01T11:00:00Z",
    )
    assert prop_ev["sync_policy"] == "manual"
    prop_resched = mcp.propose_event_reschedule(
        clerk_id=user_a["sub"],
        event_id=ev_a["id"],
        starts_at="2026-07-02T10:00:00Z",
        ends_at="2026-07-02T11:00:00Z",
    )
    assert prop_resched["sync_policy"] == "manual"
    assert ass_a["id"] is not None


def test_tracker_and_calendar_latency_benchmarks(db_sessions):
    current = {"sub": "user_09b_perf", "email": "perf@example.com"}
    with db_sessions.begin() as db:
        prof = _seed_profile(db, current["sub"], current["email"])
        for idx in range(25):
            db.add(
                ApplicationTrackingRecord(
                    profile_id=prof.id,
                    provenance="EXTERNAL",
                    company_name=f"Company {idx}",
                    job_title=f"Role {idx}",
                    outcome_stage="APPLIED",
                )
            )
            db.add(
                CareerEvent(
                    profile_id=prof.id,
                    event_type="prep",
                    title=f"Prep {idx}",
                    starts_at=datetime.now(UTC) + timedelta(days=idx),
                    ends_at=datetime.now(UTC) + timedelta(days=idx, hours=1),
                )
            )

    client = TestClient(_make_app(db_sessions, current))
    tracker_ms: list[float] = []
    cal_ms: list[float] = []
    for _ in range(20):
        t0 = time.perf_counter()
        assert client.get("/tracker/applications").status_code == 200
        tracker_ms.append((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        assert client.get("/calendar/events").status_code == 200
        cal_ms.append((time.perf_counter() - t1) * 1000)

    tracker_p95 = sorted(tracker_ms)[int(len(tracker_ms) * 0.95)]
    cal_p95 = sorted(cal_ms)[int(len(cal_ms) * 0.95)]
    print(
        json.dumps(
            {
                "tracker_p50_ms": round(statistics.median(tracker_ms), 2),
                "tracker_p95_ms": round(tracker_p95, 2),
                "calendar_p50_ms": round(statistics.median(cal_ms), 2),
                "calendar_p95_ms": round(cal_p95, 2),
            }
        )
    )
    assert tracker_p95 < 500
    assert cal_p95 < 500
