from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from hiristai_database.models import ResumeParse
from hiristai_database.resume_jobs import (
    claim_resume,
    finish_resume,
    overdue_resume_jobs,
    release_dispatch,
    reserve_dispatch_batch,
)

from src.modules.user.tests.test_profiles import PDF, PREFS, pdf, upload


def test_overdue_check_uses_current_pending_jobs(client, headers):
    auth = headers("user_overdue_resume")
    assert client.post("/profile", headers=auth, json=PREFS).is_success
    old = UUID(upload(client, auth, pdf(), "old.pdf", PDF).json()["resume"]["id"])
    active = UUID(
        upload(client, auth, pdf(), "new.pdf", PDF, previous=str(old)).json()["resume"][
            "id"
        ]
    )
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=2)
    with client.app.state.sessions.begin() as db:
        db.get(ResumeParse, old).next_attempt_at = now - timedelta(hours=1)
        active_job = db.get(ResumeParse, active)
        assert overdue_resume_jobs(db, cutoff) == (0, None)
        active_job.next_attempt_at = now - timedelta(minutes=3)
        active_job.dispatch_after = now + timedelta(seconds=30)
        assert overdue_resume_jobs(db, cutoff) == (1, active_job.next_attempt_at)
        active_job.status = "processing"
        assert overdue_resume_jobs(db, cutoff) == (0, None)


def test_dispatch_retry_and_worker_recovery(client, headers):
    owner = headers("user_resume_recovery")
    assert client.post("/profile", headers=owner, json=PREFS).is_success
    upload_id = uuid4()
    assert upload(client, owner, pdf(), "sample.pdf", PDF, str(upload_id)).is_success
    sessions = client.app.state.sessions

    now = datetime.now(UTC)
    with sessions.begin() as db:
        ids, reservation = reserve_dispatch_batch(db, now)
        assert upload_id in ids
    with sessions.begin() as db:
        assert upload_id not in reserve_dispatch_batch(db, now)[0]
        release_dispatch(db, [upload_id], reservation, now)
    with sessions.begin() as db:
        assert upload_id in reserve_dispatch_batch(db, now)[0]

    with sessions.begin() as db:
        first = claim_resume(db, upload_id, 180)
        assert first is not None
    with sessions.begin() as db:
        assert claim_resume(db, upload_id, 180) is None
        db.get(ResumeParse, upload_id).claim_expires_at = now
    with sessions.begin() as db:
        assert upload_id not in reserve_dispatch_batch(db, now)[0]
        job = db.get(ResumeParse, upload_id)
        assert job.status == "pending"
        assert job.next_attempt_at == now + timedelta(seconds=10)
        assert claim_resume(db, upload_id, 180) is None
        job.next_attempt_at = now

    for attempt, delay in ((2, 30), (3, 60), (4, None)):
        with sessions.begin() as db:
            claim = claim_resume(db, upload_id, 180)
            assert claim is not None
        with sessions.begin() as db:
            assert not finish_resume(db, first, result={"content": "stale"})
            assert finish_resume(
                db, claim, error_code="storage_unavailable", retryable=True
            )
            job = db.get(ResumeParse, upload_id)
            assert job.attempt_count == attempt
            if delay is not None:
                assert job.status == "pending"
                assert job.next_attempt_at > now + timedelta(seconds=delay)
                job.next_attempt_at = now
            else:
                assert job.status == "failed"
                assert job.error_code == "retry_exhausted"
    status = client.get("/profile", headers=owner).json()["resume"]["parsing"]
    assert status == {"status": "failed"}

    replacement = upload(
        client, owner, pdf(), "replacement.pdf", PDF, previous=str(upload_id)
    ).json()["resume"]
    with sessions.begin() as db:
        claim = claim_resume(db, UUID(replacement["id"]), 180)
        assert claim is not None
        assert finish_resume(db, claim, result={"content": "synthetic resume"})
    assert client.get("/profile", headers=owner).json()["resume"]["parsing"] == {
        "status": "parsed"
    }
