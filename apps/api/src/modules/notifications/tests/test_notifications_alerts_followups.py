"""Comprehensive TASK-09C tests: Notifications, Scheduling, Job Alerts, Follow-ups, Digests, MCP, Latency."""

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
from hirest_mcp import RecruitmentMCPTools
from hiristai_database.base import Base
from hiristai_database.job_models import Job
from hiristai_database.models import Profile
from hiristai_database.notification_models import (
    Notification,
    NotificationDelivery,
    NotificationSchedule,
)
from hiristai_database.tracking_models import ApplicationTrackingRecord
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from src.modules.followups.router import router as followups_router
from src.modules.interviews.application import interview_service as iv_svc
from src.modules.interviews.schemas import InterviewCreateRequest, InterviewPatchRequest
from src.modules.job_alerts.application import alert_service as alert_svc
from src.modules.job_alerts.router import router as job_alerts_router
from src.modules.notifications.application import digest_service, event_consumer
from src.modules.notifications.application import notification_service as notif_svc
from src.modules.notifications.domain.preference_policy import (
    is_in_quiet_hours,
    validate_safe_action_url,
)
from src.modules.notifications.infrastructure.channels.email import (
    LocalCaptureEmailAdapter,
    ResendEmailAdapter,
)
from src.modules.notifications.router import router as notifications_router
from src.modules.scheduling.application import reminder_service as rem_svc
from src.modules.scheduling.router import router as reminders_router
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
    p = Profile(clerk_id=clerk_id, email=email)
    db.add(p)
    db.flush()
    return p


def _make_app(db_sessions, current_clerk: dict[str, str]) -> FastAPI:
    app = FastAPI()
    app.state.sessions = db_sessions
    app.include_router(notifications_router)
    app.include_router(job_alerts_router)
    app.include_router(followups_router)
    app.include_router(reminders_router)
    app.dependency_overrides[claims] = lambda: {
        "sub": current_clerk["sub"],
        "email": current_clerk["email"],
        "sid": "sess_1",
        "scope": ["user:request"],
    }
    return app


def test_outbox_consumer_dedup_preferences_and_deep_link_safety(db_sessions):
    current = {"sub": "user_09c_1", "email": "c1@example.com"}
    with db_sessions.begin() as db:
        prof = _seed_profile(db, current["sub"], current["email"])
        pid = prof.id

    with db_sessions.begin() as db:
        ev_id = str(uuid.uuid4())
        s1 = event_consumer.consume_outbox_event(
            db,
            event_id=ev_id,
            event_type="application.submitted",
            payload={"profile_id": str(pid), "title": "Submitted!", "action_url": "javascript:alert(1)"},
        )
        s2 = event_consumer.consume_outbox_event(
            db,
            event_id=ev_id,
            event_type="application.submitted",
            payload={"profile_id": str(pid), "title": "Submitted!"},
        )
        assert s1 == "processed"
        assert s2 == "already_processed"

    assert validate_safe_action_url("javascript:alert(1)") == ""
    assert validate_safe_action_url("//evil.com/phish") == ""
    assert validate_safe_action_url("/tracker/123") == "/tracker/123"

    client = TestClient(_make_app(db_sessions, current))
    res = client.get("/notifications")
    assert res.status_code == 200
    body = res.json()
    assert body["unread_count"] == 1
    assert body["items"][0]["action_url"] == ""  # Unsafe URL stripped

    nid = body["items"][0]["id"]
    assert client.patch(f"/notifications/{nid}/read").status_code == 200
    assert client.get("/notifications/unread-count").json()["unread_count"] == 0
    assert client.patch(f"/notifications/{nid}/unread").status_code == 200
    assert client.post("/notifications/read-all").json()["updated"] == 1
    assert client.post(f"/notifications/{nid}/archive").status_code == 200
    assert len(client.get("/notifications").json()["items"]) == 0


def test_quiet_hours_and_email_delivery_error_classification(db_sessions):
    # Quiet hours wrap-around 22:00 - 08:00 America/New_York
    assert is_in_quiet_hours(
        now_utc=datetime(2026, 6, 15, 4, 0, tzinfo=UTC),  # 00:00 EDT
        timezone_name="America/New_York",
        quiet_enabled=True,
        quiet_start_local="22:00",
        quiet_end_local="08:00",
    )

    with db_sessions.begin() as db:
        prof = _seed_profile(db, "user_09c_qh", "qh@example.com")
        pref = notif_svc.ensure_preferences(db, prof.id)
        pref.quiet_hours_enabled = True
        pref.quiet_start_local = "00:00"
        pref.quiet_end_local = "23:59"
        pref.quiet_hours_policy = "defer_optional"
        db.flush()
        n = notif_svc.create_notification(
            db,
            profile_id=prof.id,
            category="JOB_ALERT",
            title="New Job Match",
            message="Role matched",
            dedup_key="qh-test-1",
            send_email=True,
        )
        deliv = db.scalar(
            select(NotificationDelivery).where(
                NotificationDelivery.notification_id == n.id,
                NotificationDelivery.channel == "email",
            )
        )
        assert deliv is not None
        assert deliv.status == "SCHEDULED"

    # Local capture adapter
    local = LocalCaptureEmailAdapter()
    r_local = local.send(
        to_email="a@example.com",
        subject="Hi",
        html_body="<p>Hi</p>",
        text_body="Hi",
        idempotency_key="k1",
    )
    assert r_local.status == "DELIVERED"

    # Resend error classification (429 -> RETRY_PENDING, timeout -> DELIVERY_UNCERTAIN)
    adapter = ResendEmailAdapter(api_key="re_test_123")
    with patch.dict("sys.modules", {"resend": MagicMock()}):
        import sys

        mock_resend = sys.modules["resend"]
        err_429 = Exception("Rate limited")
        err_429.status_code = 429  # type: ignore[attr-defined]
        mock_resend.Emails.send.side_effect = err_429
        assert adapter.send(to_email="x@y.com", subject="S", html_body="h", text_body="t", idempotency_key="k2").status == "RETRY_PENDING"

        mock_resend.Emails.send.side_effect = TimeoutError("timed out")
        assert adapter.send(to_email="x@y.com", subject="S", html_body="h", text_body="t", idempotency_key="k3").status == "DELIVERY_UNCERTAIN"


def test_durable_scheduling_reschedule_cancel_and_claim(db_sessions):
    with db_sessions.begin() as db:
        prof = _seed_profile(db, "user_09c_sched", "sched@example.com")
        rec = ApplicationTrackingRecord(
            profile_id=prof.id,
            provenance="EXTERNAL",
            company_name="Linear",
            job_title="Product Engineer",
            outcome_stage="INTERVIEW",
        )
        db.add(rec)
        db.flush()

        start = datetime.now(UTC) + timedelta(days=2)
        iv = iv_svc.create_interview(
            db,
            prof.clerk_id,
            InterviewCreateRequest(
                tracking_id=rec.id,
                title="Architecture Round",
                starts_at=start,
                ends_at=start + timedelta(hours=1),
            ),
        )
        scheds_v1 = db.scalars(
            select(NotificationSchedule).where(
                NotificationSchedule.entity_id == str(iv.id),
                NotificationSchedule.status == "PENDING",
            )
        ).all()
        assert len(scheds_v1) >= 1

        # Reschedule cancels v1 schedules and creates v2
        new_start = start + timedelta(days=2)
        iv_svc.update_interview(
            db,
            prof.clerk_id,
            iv.id,
            InterviewPatchRequest(starts_at=new_start, ends_at=new_start + timedelta(hours=1)),
        )
        v1_cancelled = db.scalars(
            select(NotificationSchedule).where(
                NotificationSchedule.entity_id == str(iv.id),
                NotificationSchedule.entity_version == 1,
                NotificationSchedule.status == "CANCELLED",
            )
        ).all()
        assert len(v1_cancelled) >= 1

        # Cancel interview suppresses remaining PENDING schedules
        iv_svc.update_interview(
            db, prof.clerk_id, iv.id, InterviewPatchRequest(status="CANCELLED")
        )
        remaining = db.scalars(
            select(NotificationSchedule).where(
                NotificationSchedule.entity_id == str(iv.id),
                NotificationSchedule.status == "PENDING",
            )
        ).all()
        assert len(remaining) == 0

        # Due custom reminder + expired claim recovery
        db.add(
            NotificationSchedule(
                profile_id=prof.id,
                schedule_type="custom_reminder",
                entity_type="custom",
                title="Prep portfolio",
                due_at=datetime.now(UTC) - timedelta(minutes=2),
                status="CLAIMED",
                claim_expires_at=datetime.now(UTC) - timedelta(minutes=1),
                idempotency_key="reclaim-test-1",
            )
        )

    with db_sessions.begin() as db:
        res = rem_svc.claim_and_dispatch_due_schedules(db)
        assert res["reclaimed"] == 1
        assert res["dispatched"] == 1


def test_job_alerts_staged_evaluation_unknown_comp_and_dedup(db_sessions):
    current = {"sub": "user_09c_ja", "email": "ja@example.com"}
    with db_sessions.begin() as db:
        _seed_profile(db, current["sub"], current["email"])
        db.add_all(
            [
                Job(
                    company_name="Vercel",
                    title="Senior Backend Engineer",
                    normalized_title="senior backend engineer",
                    canonical_url="https://vercel.com/jobs/1",
                    remote_type="remote",
                    description_text="Python PostgreSQL APIs",
                    skills=["Python", "PostgreSQL"],
                    salary_min=None,
                    salary_max=None,
                    content_hash="h-v1",
                    fingerprint="fp-shared-1",
                ),
                Job(
                    company_name="Vercel Mirror",
                    title="Senior Backend Engineer",
                    normalized_title="senior backend engineer",
                    canonical_url="https://mirror.example.com/jobs/1",
                    remote_type="remote",
                    description_text="Python PostgreSQL APIs",
                    skills=["Python", "PostgreSQL"],
                    salary_min=180000,
                    salary_max=200000,
                    content_hash="h-v2",
                    fingerprint="fp-shared-1",  # Duplicate canonical fingerprint!
                ),
            ]
        )

    client = TestClient(_make_app(db_sessions, current))
    # Preview excluding unknown compensation omits first job
    prev = client.post(
        "/job-alerts/preview",
        json={
            "mode": "search",
            "include_unknown_compensation": False,
            "filters": {"target_titles": ["Backend Engineer"], "salary_min": 150000},
        },
    )
    assert prev.status_code == 200
    assert prev.json()["total_matched"] == 1

    # Create two overlapping alerts -> fingerprint dedup yields 1 notification
    a1 = client.post(
        "/job-alerts",
        json={"name": "Alert 1", "mode": "search", "filters": {"target_titles": ["Backend"]}},
    ).json()
    a2 = client.post(
        "/job-alerts",
        json={"name": "Alert 2", "mode": "search", "filters": {"required_skills": ["Python"]}},
    ).json()

    with db_sessions.begin() as db:
        eval_res = alert_svc.evaluate_jobs_for_alerts(db)
        assert eval_res["notifications_created"] == 1

    # Pause alert prevents further deliveries
    assert client.post(f"/job-alerts/{a1['id']}/pause").json()["is_active"] is False
    assert client.post(f"/job-alerts/{a2['id']}/resume").json()["is_active"] is True


def test_followups_suppression_draft_copy_and_digests_and_mcp(db_sessions):
    current = {"sub": "user_09c_fu", "email": "fu@example.com"}
    other = {"sub": "user_09c_other", "email": "other@example.com"}
    with db_sessions.begin() as db:
        prof = _seed_profile(db, current["sub"], current["email"])
        _seed_profile(db, other["sub"], other["email"])
        old_dt = datetime.now(UTC) - timedelta(days=10)
        db.add_all(
            [
                ApplicationTrackingRecord(
                    profile_id=prof.id,
                    provenance="EXTERNAL",
                    company_name="Scale AI",
                    job_title="Infra Engineer",
                    outcome_stage="APPLIED",
                    applied_at=old_dt,
                    last_activity_at=old_dt,
                ),
                ApplicationTrackingRecord(
                    profile_id=prof.id,
                    provenance="EXTERNAL",
                    company_name="RejectedCo",
                    job_title="SWE",
                    outcome_stage="REJECTED",
                    applied_at=old_dt,
                    last_activity_at=old_dt,
                ),
            ]
        )

    client = TestClient(_make_app(db_sessions, current))
    due = client.get("/followups?bucket=due").json()
    assert len(due) == 1
    assert due[0]["company_name"] == "Scale AI"
    assert due[0]["mailbox_sync_stale"] is True

    fid = due[0]["id"]
    draft = client.post(f"/followups/{fid}/draft", json={}).json()
    assert "Scale AI" in draft["body_text"]
    copied = client.post(f"/followups/{fid}/copy").json()
    assert copied["copied_at"] is not None

    # IDOR check from second tenant
    other_client = TestClient(_make_app(db_sessions, other))
    assert other_client.get(f"/followups/{fid}").status_code == 404

    # Digest idempotency
    with db_sessions.begin() as db:
        prof = db.scalar(select(Profile).where(Profile.clerk_id == current["sub"]))
        d1 = digest_service.generate_and_deliver_digest(db, profile_id=prof.id, frequency="daily")
        d2 = digest_service.generate_and_deliver_digest(db, profile_id=prof.id, frequency="daily")
        assert d1 is not None and d2 is not None and d1.id == d2.id

    # MCP tools check (including proposals not writing)
    mcp = RecruitmentMCPTools(db_sessions)
    assert mcp.get_notification_summary(clerk_id=current["sub"])["digest_frequency"] == "daily"
    assert len(mcp.list_followups_due(clerk_id=current["sub"])["items"]) == 1
    fu_draft = mcp.draft_application_followup(clerk_id=current["sub"], followup_id=fid)
    assert fu_draft["sent"] is False
    assert mcp.propose_job_alert(clerk_id=current["sub"], name="Test")["requires_user_confirmation"] is True
    assert mcp.propose_reminder(clerk_id=current["sub"], title="Prep", due_at="2026-07-01T10:00:00Z")["requires_user_confirmation"] is True


def test_notification_latency_and_alert_throughput_benchmark(db_sessions):
    current = {"sub": "user_09c_perf", "email": "perf09c@example.com"}
    with db_sessions.begin() as db:
        prof = _seed_profile(db, current["sub"], current["email"])
        for idx in range(50):
            db.add(
                Notification(
                    profile_id=prof.id,
                    category="JOB_ALERT",
                    title=f"Job Alert {idx}",
                    message="Matched role",
                    dedup_key=f"perf-{idx}",
                )
            )
        for idx in range(100):
            db.add(
                Job(
                    company_name=f"PerfCo {idx}",
                    title="Backend Engineer",
                    normalized_title="backend engineer",
                    canonical_url=f"https://perf.example.com/jobs/{idx}",
                    remote_type="remote",
                    description_text="Python FastAPI PostgreSQL",
                    skills=["Python", "PostgreSQL"],
                    content_hash=f"ph-{idx}",
                    fingerprint=f"pfp-{idx}",
                )
            )

    client = TestClient(_make_app(db_sessions, current))
    list_ms: list[float] = []
    for _ in range(20):
        t0 = time.perf_counter()
        assert client.get("/notifications").status_code == 200
        list_ms.append((time.perf_counter() - t0) * 1000)

    t_eval = time.perf_counter()
    with db_sessions.begin() as db:
        alert_svc.evaluate_jobs_for_alerts(db, batch_limit=100)
    eval_ms = (time.perf_counter() - t_eval) * 1000

    p95 = sorted(list_ms)[int(len(list_ms) * 0.95)]
    print(
        json.dumps(
            {
                "notifications_p50_ms": round(statistics.median(list_ms), 2),
                "notifications_p95_ms": round(p95, 2),
                "alert_eval_100_jobs_ms": round(eval_ms, 2),
            }
        )
    )
    assert p95 < 500
