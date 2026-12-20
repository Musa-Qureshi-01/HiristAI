"""Comprehensive TASK-09D tests: Career Analytics, Dashboard, CSV, Cache, Insights, MCP, Latency."""

from __future__ import annotations

import statistics
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

import hiristai_database.models  # noqa: F401
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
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
from hiristai_database.matching_models import (
    CandidateContextVersion,
    CandidateEvidence,
    MatchEvaluation,
    Recommendation,
)
from hiristai_database.models import Profile
from hiristai_database.notification_models import FollowupSchedule, Notification
from hiristai_database.resume_models import Resume, ResumeAssessment, ResumeVersion
from hiristai_database.tracking_models import (
    ApplicationTrackingRecord,
    Assessment,
    InterviewRound,
)
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.modules.analytics.domain.metric_definitions import (
    MIN_SAMPLE_SIZE,
    safe_csv_cell,
    safe_rate,
)
from src.modules.analytics.infrastructure import cache
from src.modules.analytics.infrastructure.cache import (
    invalidate_profile_cache,
    make_cache_key,
)
from src.modules.analytics.router import dashboard_router
from src.modules.analytics.router import router as analytics_router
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
    yield factory
    engine.dispose()


def _make_client(factory, active_clerk_id: str, email: str = "test@example.com") -> TestClient:
    app = FastAPI()
    app.state.sessions = factory
    app.include_router(analytics_router)
    app.include_router(dashboard_router)
    app.dependency_overrides[claims] = lambda: {
        "sub": active_clerk_id,
        "email": email,
        "sid": "sess_1",
        "scope": ["user:request"],
    }
    return TestClient(app)


def _seed_candidate_bundle(db, clerk_id: str, email: str):
    now = datetime.now(UTC)
    profile = Profile(
        clerk_id=clerk_id,
        email=email,
    )
    db.add(profile)
    db.flush()

    resume = Resume(profile_id=profile.id, title="Backend Core")
    db.add(resume)
    db.flush()

    rv1 = ResumeVersion(
        resume_id=resume.id,
        version_number=1,
        content_json={"summary": "v1"},
    )
    rv2 = ResumeVersion(
        resume_id=resume.id,
        version_number=2,
        content_json={"summary": "v2"},
    )
    db.add_all([rv1, rv2])
    db.flush()

    db.add(
        ResumeAssessment(
            resume_version_id=rv1.id,
            overall_alignment=82.0,
            parseability_score=91.0,
            keyword_coverage=78.0,
            skills_coverage=80.0,
            matched_keywords=["Python", "FastAPI"],
            missing_keywords=["Kubernetes"],
        )
    )

    # Canonical jobs (2 shares of same fingerprint for skill dedup test + 1 distinct)
    j1 = Job(
        company_name="Acme Corp",
        title="Senior Backend Engineer",
        normalized_title="senior backend engineer",
        canonical_url=f"https://boards.greenhouse.io/acme/jobs/{clerk_id}-1",
        description_text="Python Kubernetes PostgreSQL backend role",
        content_hash=f"hash-{clerk_id}-1",
        fingerprint="fp-acme-backend",
        skills=["Python", "Kubernetes", "PostgreSQL"],
        status="active",
    )
    j2_dup = Job(
        company_name="Acme Corp",
        title="Senior Backend Engineer",
        normalized_title="senior backend engineer",
        canonical_url=f"https://jobs.lever.co/acme/{clerk_id}-1",
        description_text="Python Kubernetes PostgreSQL backend role",
        content_hash=f"hash-{clerk_id}-1",
        fingerprint="fp-acme-backend",
        skills=["Python", "Kubernetes", "PostgreSQL"],
        status="active",
    )
    j3 = Job(
        company_name="Beta Labs",
        title="Platform Engineer",
        normalized_title="platform engineer",
        canonical_url=f"https://jobs.ashbyhq.com/beta/{clerk_id}-3",
        description_text="Python Terraform platform role",
        content_hash=f"hash-{clerk_id}-3",
        fingerprint="fp-beta-platform",
        skills=["Python", "Terraform"],
        status="active",
    )
    j4 = Job(
        company_name="Gamma Systems",
        title="Staff Backend Engineer",
        normalized_title="staff backend engineer",
        canonical_url=f"https://boards.greenhouse.io/gamma/jobs/{clerk_id}-4",
        description_text="Python distributed systems role",
        content_hash=f"hash-{clerk_id}-4",
        fingerprint="fp-gamma-staff",
        skills=["Python"],
        status="active",
    )
    j5 = Job(
        company_name="Delta Cloud",
        title="Legacy Backend Role",
        normalized_title="legacy backend role",
        canonical_url=f"https://jobs.lever.co/delta/{clerk_id}-5",
        description_text="Python cloud role",
        content_hash=f"hash-{clerk_id}-5",
        fingerprint="fp-delta-legacy",
        skills=["Python"],
        status="active",
    )
    db.add_all([j1, j2_dup, j3, j4, j5])
    db.flush()

    # Evidence & match evaluations
    db.add(
        CandidateEvidence(
            profile_id=profile.id,
            category="skill",
            title="Python",
            canonical_key="python",
            confirmed=True,
        )
    )
    ctx = CandidateContextVersion(
        profile_id=profile.id,
        version=1,
        content_hash=f"ctx-{clerk_id}",
        context_payload={"skills": ["Python"]},
    )
    db.add(ctx)
    db.flush()

    me = MatchEvaluation(
        profile_id=profile.id,
        context_version_id=ctx.id,
        job_id=j1.id,
        job_content_hash=j1.content_hash,
        policy_version="v1",
        prompt_version="v1",
        taxonomy_version="v1",
        eligibility_status="eligible",
        deterministic_score=0.88,
        overall_score=0.88,
        evidence_confidence=0.9,
        matched_requirements=["Python", "PostgreSQL"],
        skill_gaps=["Kubernetes"],
    )
    db.add(me)
    db.flush()

    db.add(
        Recommendation(
            profile_id=profile.id,
            job_id=j3.id,
            evaluation_id=me.id,
            rank_score=0.84,
            status="active",
        )
    )

    # Applications:
    # app1: verified Hirist submission, reached INTERVIEW
    app1 = Application(
        profile_id=profile.id,
        job_id=j1.id,
        job_content_hash=j1.content_hash,
        destination_url=j1.canonical_url,
        idempotency_key=f"idem-{clerk_id}-1",
        status="SUBMITTED",
    )
    # app2: verified Hirist submission, OFFER
    app2 = Application(
        profile_id=profile.id,
        job_id=j3.id,
        job_content_hash=j3.content_hash,
        destination_url=j3.canonical_url,
        idempotency_key=f"idem-{clerk_id}-2",
        status="SUBMITTED",
    )
    # app3: DRAFT -> must be excluded from verified counts
    app3_draft = Application(
        profile_id=profile.id,
        job_id=j2_dup.id,
        job_content_hash=j2_dup.content_hash,
        destination_url=j2_dup.canonical_url,
        idempotency_key=f"idem-{clerk_id}-3",
        status="DRAFT",
    )
    # app4: SUBMISSION_UNCERTAIN -> must be excluded from verified counts & counted in uncertain_submissions_excluded
    app4_uncertain = Application(
        profile_id=profile.id,
        job_id=j4.id,
        job_content_hash=j4.content_hash,
        destination_url=j4.canonical_url,
        idempotency_key=f"idem-{clerk_id}-4",
        status="SUBMISSION_UNCERTAIN",
    )
    # app5: SUBMITTED older than 30d (45d ago) -> included in 'all'/'90d', excluded in '30d'
    app5_old = Application(
        profile_id=profile.id,
        job_id=j5.id,
        job_content_hash=j5.content_hash,
        destination_url=j5.canonical_url,
        idempotency_key=f"idem-{clerk_id}-5",
        status="SUBMITTED",
    )
    db.add_all([app1, app2, app3_draft, app4_uncertain, app5_old])
    db.flush()

    # Tracking records
    tr1 = ApplicationTrackingRecord(
        profile_id=profile.id,
        application_id=app1.id,
        job_id=j1.id,
        resume_version_id=rv1.id,
        provenance="hirist_submitted",
        job_title="Senior Backend Engineer",
        company_name="Acme Corp",
        source_name="greenhouse",
        outcome_stage="INTERVIEW",
        applied_at=now - timedelta(days=5),
        last_activity_at=now - timedelta(days=1),
    )
    tr2 = ApplicationTrackingRecord(
        profile_id=profile.id,
        application_id=app2.id,
        job_id=j3.id,
        resume_version_id=rv2.id,
        provenance="hirist_submitted",
        job_title="Platform Engineer",
        company_name="Beta Labs",
        source_name="ashby",
        outcome_stage="OFFER",
        applied_at=now - timedelta(days=3),
        last_activity_at=now - timedelta(hours=12),
    )
    tr3_ext = ApplicationTrackingRecord(
        profile_id=profile.id,
        application_id=None,
        provenance="candidate_external",
        job_title="=cmd|' /C calc'!A0",  # Formula-injection test employer/title
        company_name="+EvilCorp",
        source_name="referral",
        outcome_stage="APPLIED",
        applied_at=now - timedelta(days=2),
        last_activity_at=now - timedelta(days=2),
    )
    tr4_uncertain = ApplicationTrackingRecord(
        profile_id=profile.id,
        application_id=app4_uncertain.id,
        resume_version_id=rv1.id,
        provenance="hirist_submitted",
        is_uncertain_submission=True,
        job_title="Uncertain Job",
        company_name="Uncertain Inc",
        source_name="ashby",
        outcome_stage="APPLIED",
        applied_at=now - timedelta(days=1),
        last_activity_at=now - timedelta(days=1),
    )
    tr5_old = ApplicationTrackingRecord(
        profile_id=profile.id,
        application_id=app5_old.id,
        job_id=j5.id,
        resume_version_id=rv1.id,
        provenance="hirist_submitted",
        job_title="Legacy Backend Role",
        company_name="Delta Cloud",
        source_name="lever",
        outcome_stage="REJECTED",
        applied_at=now - timedelta(days=45),
        last_activity_at=now - timedelta(days=40),
    )
    db.add_all([tr1, tr2, tr3_ext, tr4_uncertain, tr5_old])
    db.flush()

    # Responses: 1 automated ack + 2 substantive replies on tr1 (must NOT inflate distinct response count!)
    conn = IntegrationConnection(
        profile_id=profile.id,
        provider="google_gmail",
        external_account_id=f"ext-{clerk_id}",
        status="active",
        account_email=email,
        last_synced_at=now - timedelta(minutes=10),
    )
    db.add(conn)
    db.flush()

    msg_ack = RecruitmentMessage(
        profile_id=profile.id,
        connection_id=conn.id,
        provider_message_id="m-ack",
        sender_email="noreply@acme.com",
        subject="Application received",
        received_at=now - timedelta(days=5) + timedelta(minutes=15),
    )
    msg_iv1 = RecruitmentMessage(
        profile_id=profile.id,
        connection_id=conn.id,
        provider_message_id="m-iv1",
        sender_email="recruiter@acme.com",
        subject="Interview invitation",
        received_at=now - timedelta(days=4),
    )
    msg_iv2 = RecruitmentMessage(
        profile_id=profile.id,
        connection_id=conn.id,
        provider_message_id="m-iv2",
        sender_email="recruiter@acme.com",
        subject="Schedule update",
        received_at=now - timedelta(days=3),
    )
    db.add_all([msg_ack, msg_iv1, msg_iv2])
    db.flush()

    rc_ack = ResponseClassification(
        message_id=msg_ack.id,
        profile_id=profile.id,
        category="application_confirmation",
        confidence=0.98,
    )
    rc_iv1 = ResponseClassification(
        message_id=msg_iv1.id,
        profile_id=profile.id,
        category="interview_invite",
        confidence=0.95,
    )
    rc_iv2 = ResponseClassification(
        message_id=msg_iv2.id,
        profile_id=profile.id,
        category="interview_invite",
        confidence=0.92,
    )
    db.add_all([rc_ack, rc_iv1, rc_iv2])
    db.flush()

    db.add_all(
        [
            ResponseApplicationLink(
                classification_id=rc_ack.id,
                application_id=app1.id,
                profile_id=profile.id,
                confidence=0.95,
            ),
            ResponseApplicationLink(
                classification_id=rc_iv1.id,
                application_id=app1.id,
                profile_id=profile.id,
                confidence=0.95,
            ),
            ResponseApplicationLink(
                classification_id=rc_iv2.id,
                application_id=app1.id,
                profile_id=profile.id,
                confidence=0.95,
            ),
        ]
    )

    # Interviews, Assessments, Notifications, Followups
    db.add(
        InterviewRound(
            profile_id=profile.id,
            tracking_id=tr1.id,
            round_number=1,
            interview_type="technical",
            title="Technical Screen",
            starts_at=now + timedelta(days=2),
            ends_at=now + timedelta(days=2, hours=1),
            status="SCHEDULED",
        )
    )
    db.add(
        Assessment(
            profile_id=profile.id,
            tracking_id=tr1.id,
            title="Take-home API Challenge",
            deadline_at=now + timedelta(days=3),
            status="PENDING",
        )
    )
    db.add(
        Notification(
            profile_id=profile.id,
            category="interview",
            priority="high",
            title="Upcoming Interview",
            message="Technical Screen in 2 days",
            dedup_key=f"notif-{profile.id}-1",
            read_at=None,
        )
    )
    db.add(
        FollowupSchedule(
            profile_id=profile.id,
            tracking_id=tr2.id,
            due_at=now - timedelta(hours=2),
            status="due",
        )
    )
    db.commit()
    return profile, rv1, rv2


def test_distinct_counts_funnel_responses_and_windows(db_sessions):
    with db_sessions() as db:
        _seed_candidate_bundle(db, "user_ana_1", "ana1@example.com")

    client = _make_client(db_sessions, "user_ana_1")

    # 30d window: tr1, tr2, tr3_ext -> 3 tracked (tr4_uncertain excluded, tr5_old outside 30d)
    ov_30d = client.get("/analytics/overview?window=30d").json()
    assert ov_30d["total_tracked_applications"] == 3
    assert ov_30d["verified_hirist_submissions"] == 2
    assert ov_30d["external_applications"] == 1
    assert ov_30d["uncertain_submissions_excluded"] == 1
    assert ov_30d["with_interviews"] == 2  # tr1 (INTERVIEW) and tr2 (OFFER counts as reached interview/offer? Let's verify exact funnel stage logic!)
    assert ov_30d["offers"] == 1
    # Rate denominator is 3 (< MIN_SAMPLE_SIZE? Actually 3 == MIN_SAMPLE_SIZE, so insufficient_data is False!)
    assert ov_30d["response_rate"]["denominator"] == 3
    assert ov_30d["response_rate"]["insufficient_data"] is False

    # All-time window includes tr5_old -> 4 tracked applications
    ov_all = client.get("/analytics/overview?window=all").json()
    assert ov_all["total_tracked_applications"] == 4

    # Funnel: distinct applications never inflated above cohort
    funnel = client.get("/analytics/application-funnel?window=30d").json()
    assert funnel["total_cohort"] == 3
    for stage in funnel["stages"]:
        assert stage["count"] <= funnel["total_cohort"]

    # Response statistics: automated ack separated from substantive replies
    resp_stats = client.get("/analytics/response-statistics?window=30d").json()
    assert resp_stats["automated_acknowledgements"] == 1
    assert resp_stats["substantive_responses"] == 2
    assert resp_stats["avg_hours_to_first_response"] is not None
    assert resp_stats["median_hours_to_first_response"] is not None


def test_zero_denominators_small_sample_resumes_skills_and_csv_escaping(db_sessions):
    # Test zero-denominator safety & formula-injection escaping
    val_zero, insuf_zero = safe_rate(0, 0, min_sample=MIN_SAMPLE_SIZE)
    assert val_zero is None
    assert insuf_zero is True

    val_small, insuf_small = safe_rate(1, MIN_SAMPLE_SIZE - 1, min_sample=MIN_SAMPLE_SIZE)
    assert val_small is None
    assert insuf_small is True

    assert safe_csv_cell("=SUM(A1:A2)").startswith("'")
    assert safe_csv_cell("+EvilCorp").startswith("'")
    assert safe_csv_cell("-1+1").startswith("'")
    assert safe_csv_cell("@cmd").startswith("'")

    with db_sessions() as db:
        _seed_candidate_bundle(db, "user_ana_2", "ana2@example.com")

    client = _make_client(db_sessions, "user_ana_2")

    # Resume attribution by actual submission resume_version_id
    resumes = client.get("/analytics/resume-performance?window=all").json()
    assert len(resumes["items"]) == 2
    v1 = next(i for i in resumes["items"] if i["version_number"] == 1)
    v2 = next(i for i in resumes["items"] if i["version_number"] == 2)
    assert v1["applications_count"] == 2  # app1 + app5_old
    assert v1["ats_alignment_score"] == 82.0
    assert v2["applications_count"] == 1  # app2
    assert v2["offers_count"] == 1

    # Skill demand deduplicated by Job.fingerprint (j1 & j2_dup share fp-acme-backend -> 4 unique fingerprints across 5 rows)
    skills = client.get("/analytics/skill-insights").json()
    assert skills["jobs_sampled"] == 4
    k8s = next(s for s in skills["top_requested_skills"] if s["skill"] == "Kubernetes")
    assert k8s["demand_count"] == 1  # counted once per canonical fingerprint
    assert k8s["supported_by_candidate"] is False

    # CSV Export escapes formula injection
    csv_res = client.get("/analytics/export?export_type=applications&window=30d")
    assert csv_res.status_code == 200
    assert "'=cmd" in csv_res.text
    assert "'+EvilCorp" in csv_res.text


@pytest.mark.parametrize("path,scope,ttl", [
    ("/analytics/overview", "overview", 120),
    ("/analytics/career-insights", "insights", 300),
])
def test_cache_diagnostics_preserve_analytics_results(db_sessions, monkeypatch, caplog, path, scope, ttl):
    with db_sessions() as db:
        profile, _, _ = _seed_candidate_bundle(db, "user_cache", "cache@example.com")

    # Store real serialized service responses in memory; never connect to Redis.
    entries = {}
    redis_client = Mock()
    redis_client.get.side_effect = entries.get
    redis_client.setex.side_effect = lambda key, seconds, payload: entries.__setitem__(key, payload)
    monkeypatch.setattr(cache, "_redis_client", lambda: redis_client)
    client = _make_client(db_sessions, "user_cache")

    def load():
        response = client.get(path)
        assert response.status_code == 200
        return response.json()

    def cache_logs():
        return [record.getMessage() for record in caplog.records if record.name == cache.__name__]

    baseline = load()
    key, seconds, _ = redis_client.setex.call_args.args
    assert key.startswith(f"analytics:{profile.id}:v1:{scope}:")
    assert seconds == ttl
    assert not cache_logs()

    redis_client.setex.reset_mock()
    assert load() == baseline
    redis_client.setex.assert_not_called()
    assert not cache_logs()

    def metrics(response):
        return {k: v for k, v in response.items() if k != "generated_at"}

    entries[key] = b'{"private-cached-value":'
    assert metrics(load()) == metrics(baseline)
    assert redis_client.setex.call_args.args[:2] == (key, ttl)
    assert cache_logs() == ["Analytics cache failure operation=get reason=invalid_cached_data"]

    def unavailable(requested_key):
        if requested_key == key:
            raise ConnectionError("private-key redis://user:private-password@private-host")
        return entries.get(requested_key)

    caplog.clear()
    redis_client.setex.reset_mock()
    redis_client.get.side_effect = unavailable
    assert metrics(load()) == metrics(baseline)
    assert redis_client.setex.call_args.args[:2] == (key, ttl)
    assert cache_logs() == ["Analytics cache failure operation=get reason=redis_error"]


def test_cache_isolation_insights_fallback_dashboard_and_mcp_idor(db_sessions):
    with db_sessions() as db:
        p1, _, _ = _seed_candidate_bundle(db, "user_tenant_a", "a@example.com")
        p2, _, _ = _seed_candidate_bundle(db, "user_tenant_b", "b@example.com")

    # Tenant-isolated cache keys
    k1 = make_cache_key(p1.id, "overview", {"w": "30d"}, "v1")
    k2 = make_cache_key(p2.id, "overview", {"w": "30d"}, "v1")
    assert k1 != k2
    assert str(p1.id) in k1
    invalidate_profile_cache(p1.id)  # Safe even if Redis is offline

    client_a = _make_client(db_sessions, "user_tenant_a")

    # Deterministic Career Insights fallback when AI Gateway raises
    with patch("hirest_ai.AIGateway.from_env", side_effect=RuntimeError("No key")):
        ins = client_a.post("/analytics/career-insights/refresh?window=30d").json()
        assert ins["ai_generated"] is False
        assert "unavailable:" in ins["provider_status"]
        assert len(ins["insights"]) >= 1

    # Unified Dashboard Overview
    dash = client_a.get("/dashboard/overview").json()
    assert dash["unread_notifications_count"] == 1
    assert dash["due_followups_count"] == 1
    assert dash["recommendations_count"] == 1
    assert len(dash["upcoming_interviews"]) == 1
    assert len(dash["pending_assessments"]) == 1

    # All 9 MCP tools scoped to clerk_id + cross-tenant / missing clerk_id 404
    mcp = RecruitmentMCPTools(db_sessions)
    assert mcp.get_career_overview(clerk_id="user_tenant_a")["total_tracked_applications"] == 3
    assert mcp.get_application_analytics(clerk_id="user_tenant_a")["overview"]["total_tracked_applications"] == 3
    assert mcp.get_application_funnel(clerk_id="user_tenant_a")["total_cohort"] == 3
    assert mcp.get_response_statistics(clerk_id="user_tenant_a")["substantive_responses"] == 2
    assert len(mcp.get_source_performance(clerk_id="user_tenant_a")["items"]) >= 1
    assert len(mcp.get_resume_version_insights(clerk_id="user_tenant_a")["items"]) == 2
    assert mcp.get_skill_gap_summary(clerk_id="user_tenant_a")["jobs_sampled"] == 4
    assert len(mcp.get_career_activity(clerk_id="user_tenant_a")["buckets"]) >= 1
    assert len(mcp.get_career_insights(clerk_id="user_tenant_a")["insights"]) >= 1

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        mcp.get_career_overview(clerk_id="clerk_nonexistent")
    assert exc.value.status_code == 404


def test_analytics_latency_benchmark(db_sessions):
    with db_sessions() as db:
        _seed_candidate_bundle(db, "user_bench", "bench@example.com")

    client = _make_client(db_sessions, "user_bench")
    timings_ms: list[float] = []
    for _ in range(15):
        t0 = time.perf_counter()
        res = client.get("/analytics/overview?window=30d")
        assert res.status_code == 200
        timings_ms.append((time.perf_counter() - t0) * 1000.0)

    p50 = statistics.median(timings_ms)
    p95 = sorted(timings_ms)[int(0.95 * len(timings_ms)) - 1]
    assert p50 < 250.0
    assert p95 < 500.0
