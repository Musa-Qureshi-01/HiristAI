"""Tests for Celery worker topology, routing, Beat schedule, and resume pipeline."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from celery import signals
from docx import Document
from pydantic import ValidationError

from hirest_workers.celery_app import celery_app, create_celery_app
from hirest_workers.config import WorkerConfig
from hirest_workers.queues import POOL_QUEUES, QueueName, WorkerPool
from hirest_workers.tasks.resume import (
    dispatch_pending_resumes,
    parse_content,
    parse_resume_artifact,
)


def _build_sample_pdf(path: Path) -> None:
    stream = b"BT /F1 12 Tf 72 720 Td (Jane Doe - Python FastAPI Celery) Tj ET"
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    path.write_bytes(bytes(buf))


def test_twelve_queues_and_six_pools_configured() -> None:
    assert len(QueueName) == 12
    assert len(WorkerPool) == 6
    flattened = {q for queues in POOL_QUEUES.values() for q in queues}
    assert flattened == set(QueueName)

    configured_queues = {q.name for q in celery_app.conf.task_queues}
    assert configured_queues == {q.value for q in QueueName}


def test_beat_schedule_and_reliability_defaults() -> None:
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert "discovery-incremental" in celery_app.conf.beat_schedule
    assert "maintenance-stalled-tasks" in celery_app.conf.beat_schedule


def test_company_dispatch_defaults_off_and_preserves_existing_schedules() -> None:
    disabled = create_celery_app(WorkerConfig(JOB_SEARCH_COMPANY_DISPATCH_ENABLED=False))
    enabled = create_celery_app(WorkerConfig(JOB_SEARCH_COMPANY_DISPATCH_ENABLED=True))
    name = "company-source-dispatch"
    assert name not in disabled.conf.beat_schedule
    assert enabled.conf.beat_schedule[name]["schedule"] == 60
    assert {key: value for key, value in enabled.conf.beat_schedule.items() if key != name} == disabled.conf.beat_schedule
    assert enabled.conf.beat_schedule["discovery-incremental"]["schedule"] == 20 * 60
    assert enabled.conf.beat_schedule["verification-active-listings"]["schedule"] == 6 * 3600
    for task in ("dispatch_due_company_sources", "run_company_source", "revoke_company_claims"):
        assert enabled.conf.task_routes[f"hirest_workers.tasks.jobs.{task}"]["queue"] == "discovery"


def test_jobspy_live_schedule_is_feature_gated_and_routed_to_discovery() -> None:
    disabled = create_celery_app(WorkerConfig(JOBSPY_ENABLED=False))
    enabled = create_celery_app(WorkerConfig(JOBSPY_ENABLED=True))
    assert "jobspy-pilot-dispatch" not in disabled.conf.beat_schedule
    assert enabled.conf.beat_schedule["jobspy-pilot-dispatch"]["schedule"].minute == {0, 30}
    for task in ("run_jobspy_board", "dispatch_jobspy_pilot"):
        assert enabled.conf.task_routes[f"hirest_workers.tasks.jobs.{task}"]["queue"] == "discovery"


def test_redis_accepts_loopback_or_authenticated_tls() -> None:
    local = "redis://127.0.0.1:6379/0"
    remote = "rediss://:test-password@redis.internal:6379/1?ssl_cert_reqs=required"
    config = WorkerConfig(REDIS_BROKER_URL=local, REDIS_RESULT_BACKEND=remote)
    assert config.redis_broker_url == local
    assert config.redis_result_backend == remote


def test_redis_normalizes_localhost_to_ipv4() -> None:
    config = WorkerConfig(
        REDIS_BROKER_URL="redis://localhost:6379/0",
        REDIS_RESULT_BACKEND="redis://localhost:6379/1",
    )
    assert config.redis_broker_url == "redis://127.0.0.1:6379/0"
    assert config.redis_result_backend == "redis://127.0.0.1:6379/1"


def test_jobspy_configuration_validates_proxy_and_defaults_safe_off() -> None:
    config = WorkerConfig(JOBSPY_PROXY="https://proxy.example:8443")
    assert config.jobspy_enabled is False
    assert config.jobspy_proxy == "https://proxy.example:8443"
    assert config.jobspy_boards == "naukri,indeed,linkedin"

    with pytest.raises(ValidationError):
        WorkerConfig(JOBSPY_PROXY="ftp://proxy.example:21")


@pytest.mark.parametrize(
    "url",
    [
        "redis://:test-password@redis.internal:6379/0",
        "rediss://redis.internal:6379/0?ssl_cert_reqs=required",
        "rediss://:test-password@redis.internal:6379/0?ssl_cert_reqs=none",
        "rediss://:test-password@redis.internal:6379/0?ssl_cert_reqs=required&ssl_check_hostname=false",
    ],
)
def test_redis_rejects_insecure_shared_endpoints(url: str) -> None:
    for key in ("REDIS_BROKER_URL", "REDIS_RESULT_BACKEND"):
        with pytest.raises(ValidationError) as exc:
            WorkerConfig(**{key: url})
        assert "test-password" not in str(exc.value)


def test_resume_dispatch_uses_existing_queues() -> None:
    entry = celery_app.conf.beat_schedule["resume-dispatch"]
    router = celery_app.amqp.router
    assert entry["task"] == dispatch_pending_resumes.name
    assert router.route({}, entry["task"])["queue"].name == "maintenance"
    assert router.route({}, parse_resume_artifact.name)["queue"].name == "resume"


def test_resume_worker_startup_reports_missing_settings(monkeypatch) -> None:
    module = import_module("hirest_workers.celery_app")
    monkeypatch.setattr(module, "load_dotenv", lambda _: None)
    monkeypatch.setattr(module, "os", SimpleNamespace(environ={}))
    app = create_celery_app()
    sender = Mock(app=app)
    app.amqp.queues.select(["maintenance", "resume"])
    with pytest.raises(SystemExit, match=r"DATABASE_URL.*RESUME_BUCKET.*AWS_SECRET_ACCESS_KEY"):
        signals.worker_init.send(sender=sender)

    app.amqp.queues.select(["analytics"])
    signals.worker_init.send(sender=sender)

    module.os.environ["DATABASE_URL"] = "postgresql://worker@localhost/profiles"
    app.amqp.queues.select(["maintenance"])
    signals.worker_init.send(sender=sender)


def test_docling_extracts_pdf_and_docx(tmp_path: Path) -> None:
    pdf_path = tmp_path / "resume.pdf"
    _build_sample_pdf(pdf_path)
    docx_path = tmp_path / "resume.docx"
    document = Document()
    document.add_paragraph("Jane Doe - Python FastAPI Celery")
    document.save(docx_path)
    for path in (pdf_path, docx_path):
        result = parse_content(path.read_bytes(), path.name)
        assert result["parser"] == "docling"
        assert "FastAPI" in result["content"]
