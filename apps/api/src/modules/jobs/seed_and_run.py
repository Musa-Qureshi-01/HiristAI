"""Seed verified public JobSources and execute the live discovery pipeline."""

from __future__ import annotations

import os
from datetime import UTC, datetime

from dotenv import load_dotenv
from hiristai_database.config import database_url
from hiristai_database.engine import application_engine, make_sessions
from hiristai_database.job_models import (
    Company,
    DiscoveryRun,
    Job,
    JobSource,
    JobSourceMapping,
    JobVerificationLog,
    OutboxEvent,
)
from sqlalchemy import func, select

from src.modules.jobs.ingestion import run_source_discovery, verify_job_availability

DEFAULT_SOURCES = [
    {
        "name": "Anthropic (Greenhouse)",
        "provider_type": "greenhouse",
        "board_token_or_url": "anthropic",
        "region": "north_america",
        "config": {"company_name": "Anthropic"},
    },
    {
        "name": "Palantir (Lever)",
        "provider_type": "lever",
        "board_token_or_url": "palantir",
        "region": "north_america",
        "config": {"company_name": "Palantir"},
    },
    {
        "name": "Linear (Ashby)",
        "provider_type": "ashby",
        "board_token_or_url": "linear",
        "region": "europe",
        "config": {"company_name": "Linear"},
    },
    {
        "name": "Ramp (Ashby)",
        "provider_type": "ashby",
        "board_token_or_url": "ramp",
        "region": "north_america",
        "config": {"company_name": "Ramp"},
    },
    {
        "name": "JobSpy India (Python)",
        "provider_type": "jobspy",
        "board_token_or_url": "Python Backend Engineer",
        "region": "india",
        "config": {"sites": ["indeed"], "location": "India", "results_wanted": 10},
    },
]


def main() -> None:
    load_dotenv("apps/api/.env")
    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)

    try:
        with sessions.begin() as db:
            for item in DEFAULT_SOURCES:
                existing = db.scalar(select(JobSource).where(JobSource.name == item["name"]))
                if existing is None:
                    db.add(JobSource(**item))

        print("=== RUN 1: INITIAL DISCOVERY ===", flush=True)
        with sessions.begin() as db:
            source_ids = list(
                db.scalars(select(JobSource.id).where(JobSource.enabled.is_(True))).all()
            )
        for source_id in source_ids:
            with sessions.begin() as db:
                source = db.get(JobSource, source_id)
                assert source is not None
                run = run_source_discovery(db, source)
                print(
                    f"[{source.provider_type}] {source.name}: status={run.status} "
                    f"fetched={run.jobs_fetched} created={run.jobs_created} "
                    f"updated={run.jobs_updated} deduped={run.jobs_deduped} "
                    f"duration_ms={run.duration_ms} err={run.error_message}",
                    flush=True,
                )

        print("\n=== RUN 2: IDEMPOTENCY CHECK (Linear + Palantir) ===")
        with sessions.begin() as db:
            for name in ("Linear (Ashby)", "Palantir (Lever)"):
                src = db.scalar(select(JobSource).where(JobSource.name == name))
                assert src is not None
                run = run_source_discovery(db, src)
                print(
                    f"[RE-RUN {src.provider_type}] {src.name}: status={run.status} "
                    f"fetched={run.jobs_fetched} created={run.jobs_created} "
                    f"updated={run.jobs_updated} deduped={run.jobs_deduped}"
                )

        print("\n=== VERIFICATION + OUTBOX RECONCILIATION ===")
        with sessions.begin() as db:
            sample_jobs = db.scalars(select(Job).limit(3)).all()
            for job in sample_jobs:
                log = verify_job_availability(db, job)
                print(f"Verify {job.title} ({job.company_name}): outcome={log.outcome} http={log.http_status}")

            now = datetime.now(UTC)
            pending = db.scalars(select(OutboxEvent).where(OutboxEvent.status == "pending")).all()
            for ev in pending:
                ev.status = "completed"
                ev.attempts += 1
                ev.updated_at = now
            print(f"Outbox events reconciled: {len(pending)}")

        with sessions.begin() as db:
            print("\n=== DATABASE COUNTS ===")
            for label, model in (
                ("companies", Company),
                ("job_sources", JobSource),
                ("jobs", Job),
                ("job_source_mappings", JobSourceMapping),
                ("discovery_runs", DiscoveryRun),
                ("job_verification_logs", JobVerificationLog),
                ("outbox_events", OutboxEvent),
            ):
                print(f"{label}: {db.scalar(select(func.count()).select_from(model))}")

            print("\n=== SAMPLE REAL PERSISTED JOBS ===")
            rows = db.scalars(select(Job).order_by(Job.last_seen_at.desc()).limit(6)).all()
            for j in rows:
                print(
                    f"- {j.title} | {j.company_name} | region={j.region} | remote={j.remote_type} "
                    f"| skills={j.skills[:5]} | url={j.canonical_url} | first_seen={j.first_seen_at.isoformat()}"
                )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
