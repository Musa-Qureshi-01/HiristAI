from types import SimpleNamespace
from uuid import uuid4

from celery.contrib.testing.worker import start_worker

from hirest_workers.celery_app import create_celery_app
from hirest_workers.tasks import jobs


def test_company_task_consumed_on_discovery_queue(monkeypatch):
    jobs._ensure_api_on_path()
    from src.modules.job_search.discovery import company_execution

    source_id, run_id = uuid4(), uuid4()
    consumed = []

    def execute(claim):
        consumed.append(claim)
        return "completed"

    monkeypatch.setattr(jobs, "_company_collection_enabled", lambda: True)
    monkeypatch.setattr(jobs, "_get_session_factory", lambda: (SimpleNamespace(dispose=lambda: None), object()))
    monkeypatch.setattr(company_execution, "CompanyExecution", lambda *_a, **_kw: SimpleNamespace(execute=execute))
    app = create_celery_app()
    app.conf.update(broker_url="memory://", result_backend="cache+memory://")
    with start_worker(app, pool="solo", queues=["discovery"], perform_ping_check=False):
        result = app.send_task("hirest_workers.tasks.jobs.run_company_source", args=[str(source_id), str(run_id), 7])
        assert result.get(timeout=10) == {"status": "completed", "run_id": str(run_id)}
    assert consumed == [company_execution.Claim(source_id, run_id, 7)]
