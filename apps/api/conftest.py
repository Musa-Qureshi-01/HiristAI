"""Shared pytest configuration for HiristAI Core API test suites."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type, _compiler, **_kw):
    """Allow PostgreSQL JSONB columns to compile on in-memory SQLite test engines."""
    return "JSON"
