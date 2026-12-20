"""Shared pytest configuration for HiristAI Core API test suites."""

from __future__ import annotations

import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles


def pytest_addoption(parser):
    parser.addoption(
        "--run-postgres", action="store_true", help="Run disposable PostgreSQL integration tests."
    )
    parser.addoption(
        "--run-live-provider", action="store_true", help="Run tests against real external job providers."
    )
    parser.addoption(
        "--run-renderer", action="store_true", help="Run resume export integration (may download fonts)."
    )


@pytest.fixture
def live_provider(request):
    if not request.config.getoption("--run-live-provider"):
        pytest.skip("Pass --run-live-provider to test a real external provider.")


@pytest.fixture
def renderer_integration(request, monkeypatch):
    if not request.config.getoption("--run-renderer"):
        pytest.skip("Pass --run-renderer to run resume exports that may fetch fonts.")
    monkeypatch.delenv("RESUME_BUCKET", raising=False)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type, _compiler, **_kw):
    """Allow PostgreSQL JSONB columns to compile on in-memory SQLite test engines."""
    return "JSON"
