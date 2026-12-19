from datetime import UTC, datetime, timedelta

import pytest
from src.modules.job_search.discovery.jobspy_release import assess_board_release

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def evidence(board):
    scope = {"board": board, "configuration_version": 1}
    return {
        **scope,
        "authorization_ref": "synthetic permission record",
        "access_method": "synthetic partner feed",
        "operator": "offline fixture operator",
        "cadence_minutes": 60,
        "requests_per_minute": 5,
        "permitted_fields": ["title", "listing URL"],
        "permitted_uses": ["candidate display"],
        "observation_start": NOW - timedelta(days=1),
        "observation_end": NOW + timedelta(days=1),
        "review_or_expires_at": NOW + timedelta(days=2),
        "sampling_method": "fixture sample",
        "rollback_procedure": "disable board and preserve observations",
    }, {
        **scope,
        "approved_transport_ref": "fixture transport evidence",
        "packaged_worker_ref": "fixture package evidence",
        "scheduler_owner": "fixture owner",
        "rollback_rehearsal_ref": "fixture rollback evidence",
    }


@pytest.mark.parametrize("board", ["naukri", "indeed", "linkedin"])
def test_board_release_gate_never_activates_live_collection(board):
    auth, ready = evidence(board)

    def evaluate(authorization, readiness=ready, version=1):
        return assess_board_release(
            board, configuration_version=version, now=NOW,
            authorization=authorization, readiness=readiness,
        )

    assert evaluate(auth).ready_for_review
    assert evaluate(auth).live_enabled is False
    assert not evaluate(None).ready_for_review
    assert not evaluate(auth, None).ready_for_review
    for field in auth:
        assert not evaluate({key: value for key, value in auth.items() if key != field}).ready_for_review
    other = "naukri" if board != "naukri" else "indeed"
    assert "authorization_scope_mismatch" in evaluate({**auth, "board": other}).blockers
    assert "readiness_scope_mismatch" in evaluate(auth, {**ready, "board": other}).blockers
    assert "authorization_expired" in evaluate({**auth, "review_or_expires_at": NOW}).blockers
    assert "readiness_scope_mismatch" in evaluate(auth, version=2).blockers
