"""Explicitly requested remote-feed fixture jobs on existing ingestion queues."""

from datetime import UTC, datetime
from time import sleep

from celery import shared_task
from dotenv import load_dotenv
from pydantic import ValidationError

from hirest_workers.config import WorkerConfig
from hirest_workers.tasks.jobs import _ensure_api_on_path, _get_session_factory


def _offline_admitted():
    config = WorkerConfig()
    return (
        config.remote_feed_offline_pilot_enabled
        and not config.remote_feed_collection_enabled
        and not config.remote_feed_publication_enabled
    )


@shared_task(name="hirest_workers.tasks.remote_feeds.dispatch_fixture_pilot", soft_time_limit=30, time_limit=45)
def dispatch_fixture_pilot(pages: list[dict]) -> dict:
    """Dispatch one due explicitly supplied fixture. No Beat entry invokes this task."""
    if not _offline_admitted():
        return {"status": "disabled", "dispatched": 0}
    _ensure_api_on_path()
    from src.modules.job_search.discovery.remote_pilot import FeedPageBatch, next_due_fixture

    try:
        batch = FeedPageBatch.model_validate({"pages": pages})
    except ValidationError:
        return {"status": "invalid_fixture", "dispatched": 0}
    engine, sessions = _get_session_factory()
    try:
        selected = next_due_fixture(sessions, batch, now=datetime.now(UTC))
        if selected is None:
            return {"status": "not_due", "dispatched": 0}
        run_fixture_page.apply_async(
            args=(selected.model_dump(mode="json"),), expires=120, retry=False,
            argsrepr="(<offline fixture page>,)",
        )
        return {"status": "dispatched", "dispatched": 1, "source_id": selected.source_id,
                "run_id": str(selected.run_id)}
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.remote_feeds.run_fixture_page", soft_time_limit=60, time_limit=90)
def run_fixture_page(payload: dict) -> dict:
    """Stage a single offline page under the M2 versioned lease."""
    if not _offline_admitted():
        return {"status": "disabled"}
    _ensure_api_on_path()
    from src.modules.job_search.discovery.remote_pilot import FeedPageFixture
    from src.modules.job_search.discovery.remote_pilot import run_fixture_page as stage

    try:
        fixture = FeedPageFixture.model_validate(payload)
    except ValidationError:
        return {"status": "invalid_fixture"}
    engine, sessions = _get_session_factory()
    try:
        status = stage(sessions, fixture)
        return {"status": status, "source_id": fixture.source_id, "run_id": str(fixture.run_id)}
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.remote_feeds.verify_fixture", soft_time_limit=60, time_limit=90)
def verify_fixture(payload: dict) -> dict:
    """Record one version-bound offline listing/application evidence check."""
    if not _offline_admitted():
        return {"status": "disabled"}
    _ensure_api_on_path()
    from src.modules.job_search.discovery.remote_pilot import VerificationFixture
    from src.modules.job_search.discovery.remote_pilot import verify_fixture as verify

    try:
        fixture = VerificationFixture.model_validate(payload)
    except ValidationError:
        return {"status": "invalid_fixture"}
    engine, sessions = _get_session_factory()
    try:
        check = verify(sessions, fixture)
        return {
            "status": "recorded" if check is not None else "not_claimed",
            "source_id": fixture.source_id,
            "check_id": str(check) if check is not None else None,
        }
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.remote_feeds.collect_live", soft_time_limit=150, time_limit=180)
def collect_live(source_id: str, *, india_targeted: bool = False) -> dict:
    """Collect a bounded sequential batch of public feed pages."""
    load_dotenv()
    config = WorkerConfig()
    if not config.remote_feed_collection_enabled or config.remote_feed_offline_pilot_enabled:
        return {"status": "disabled", "pages": 0}
    _ensure_api_on_path()
    from src.modules.job_search.discovery.remote_execution import RemoteFeedExecution
    from src.modules.job_search.providers.registry import REMOTE_FEED_TYPES

    if source_id not in REMOTE_FEED_TYPES or (india_targeted and source_id not in {"himalayas", "jobicy"}):
        return {"status": "invalid_source", "pages": 0}
    engine, sessions = _get_session_factory()
    try:
        execution = RemoteFeedExecution(sessions)
        pages = 0
        outcome = "not_claimed"
        limit = 5 if source_id == "himalayas" else 10 if source_id == "jobicy" else 1
        for index in range(limit):
            if index:
                sleep(3 if source_id == "himalayas" else 1)
            outcome = execution.run_live_page(source_id, india_targeted=india_targeted)
            if outcome != "committed":
                break
            pages += 1
        return {"status": outcome, "source_id": source_id, "pages": pages, "india_targeted": india_targeted}
    finally:
        engine.dispose()

