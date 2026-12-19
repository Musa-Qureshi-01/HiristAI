"""Exercise the built worker wheel with the local Core and installed dependencies."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_packaged_worker_starts_discovery_without_live_pilot():
    wheel = os.environ.get("JOBSPY_WORKER_WHEEL")
    if not wheel:
        pytest.skip("Set JOBSPY_WORKER_WHEEL to the built worker wheel for the package smoke test.")
    wheel = Path(wheel).resolve(strict=True)
    api = Path(__file__).resolve().parents[2] / "api"
    script = """
import importlib
import sys
from importlib.metadata import distribution, version
from unittest.mock import patch

wheel, api = sys.argv[1:3]
sys.path[:0] = [wheel, api, *sys.argv[3:]]
import hirest_workers
from celery.contrib.testing.worker import start_worker
from hirest_workers.tasks.jobs import collect_jobspy_pilot_fixture
import pandas as pd

assert str(hirest_workers.__file__).startswith(wheel)
assert 'python-jobspy==1.5.0' in distribution('hirest-workers').requires
assert version('python-jobspy') == '1.5.0'
module = importlib.import_module('hirest_workers.celery_app')
app = module.create_celery_app()
app.conf.update(broker_url='memory://', result_backend='cache+memory://')
with patch.object(module, 'validate_jobspy_package', wraps=module.validate_jobspy_package) as check:
    with start_worker(app, queues=['discovery'], perform_ping_check=False, shutdown_timeout=8):
        check.assert_called_once()
        assert 'hirest_workers.tasks.jobs.discover_all_sources' in app.tasks
        assert all('jobspy_pilot' not in task for task in app.tasks)
        for board in ('naukri', 'indeed', 'linkedin'):
            frame = pd.DataFrame(columns=['site', 'id', 'title', 'company', 'job_url'])
            result = collect_jobspy_pilot_fixture(board, 'engineer', fixture_scrape=lambda **_: frame)
            assert result.board_outcome == 'empty'
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, str(wheel), str(api), *sys.path],
        check=False, capture_output=True, text=True, timeout=35,
    )
    assert result.returncode == 0, result.stdout + result.stderr
