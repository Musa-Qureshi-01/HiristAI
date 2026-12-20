"""Offline regression checks for fail-open cache diagnostics."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from src.modules.analytics.infrastructure import cache


def _assert_logs(caplog, *labels):
    records = [record for record in caplog.records if record.name == cache.__name__]
    assert [record.getMessage() for record in records] == [
        f"Analytics cache failure operation={operation} reason={reason}"
        for operation, reason in labels
    ]
    assert all(record.levelname == "WARNING" and not record.exc_info for record in records)


def test_cache_disabled_and_client_init_failure(monkeypatch, caplog):
    monkeypatch.delenv("REDIS_BROKER_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    profile_id = uuid4()
    assert cache.get_cached_json("private-key") is None
    assert cache.set_cached_json("private-key", {"private-value": 1}) is None
    assert cache.invalidate_profile_cache(profile_id) == 0
    _assert_logs(caplog)

    create = Mock(side_effect=RuntimeError("redis://user:private-password@private-host"))
    monkeypatch.setitem(sys.modules, "redis", SimpleNamespace(Redis=SimpleNamespace(from_url=create)))
    url = "redis://user:private-password@private-host"
    monkeypatch.setenv("REDIS_BROKER_URL", url)
    assert cache.get_cached_json("private-key") is None
    create.assert_called_once_with(url, socket_connect_timeout=0.5, socket_timeout=0.5)
    _assert_logs(caplog, ("client_init", "redis_client_error"))


@pytest.mark.parametrize("raw,expected", [(None, None), (b"", None), (b"null", None), (b'{"count": 3}', {"count": 3})])
def test_cache_read_hit_and_miss_are_quiet(monkeypatch, caplog, raw, expected):
    client = Mock()
    client.get.return_value = raw
    monkeypatch.setattr(cache, "_redis_client", lambda: client)
    assert cache.get_cached_json("private-key") == expected
    client.get.assert_called_once_with("private-key")
    _assert_logs(caplog)


@pytest.mark.parametrize("raw", [b'{"private-value":', b"\xffprivate-value"])
def test_cache_read_corrupt_entry(monkeypatch, caplog, raw):
    client = Mock()
    client.get.return_value = raw
    monkeypatch.setattr(cache, "_redis_client", lambda: client)
    assert cache.get_cached_json("private-key") is None
    _assert_logs(caplog, ("get", "invalid_cached_data"))


def test_cache_read_redis_failure(monkeypatch, caplog):
    client = Mock()
    client.get.side_effect = ConnectionError("private-key redis://user:private-password@private-host")
    monkeypatch.setattr(cache, "_redis_client", lambda: client)
    assert cache.get_cached_json("private-key") is None
    _assert_logs(caplog, ("get", "redis_error"))


def test_cache_write_ttl_and_failures(monkeypatch, caplog):
    client = Mock()
    monkeypatch.setattr(cache, "_redis_client", lambda: client)
    assert cache.set_cached_json("private-key", {"count": 3}) is None
    client.setex.assert_called_once_with("private-key", 120, '{"count": 3}')
    client.setex.reset_mock()
    assert cache.set_cached_json("private-key", {"count": 3}, ttl_seconds=300) is None
    client.setex.assert_called_once_with("private-key", 300, '{"count": 3}')
    _assert_logs(caplog)

    client.setex.reset_mock()
    circular = {"private-value": None}
    circular["private-value"] = circular
    assert cache.set_cached_json("private-key", circular) is None
    client.setex.assert_not_called()
    client.setex.side_effect = ConnectionError("private-key private-value private-password")
    assert cache.set_cached_json("private-key", {"private-value": 1}) is None
    _assert_logs(caplog, ("set", "serialization_error"), ("set", "redis_error"))


def test_cache_invalidation_result_and_failures(monkeypatch, caplog):
    client = Mock()
    monkeypatch.setattr(cache, "_redis_client", lambda: client)
    profile_id = uuid4()
    prefix = f"analytics:{profile_id}:"
    keys = [f"{prefix}v1:overview:private-key", f"{prefix}v1:insights:private-key"]
    client.scan_iter.return_value = iter(keys)
    client.delete.return_value = 2
    assert cache.invalidate_profile_cache(profile_id) == 2
    client.scan_iter.assert_called_once_with(match=f"{prefix}*", count=100)
    client.delete.assert_called_once_with(*keys)
    client.delete.reset_mock()
    client.scan_iter.return_value = iter(())
    assert cache.invalidate_profile_cache(profile_id) == 0
    client.delete.assert_not_called()
    _assert_logs(caplog)

    client.scan_iter.side_effect = ConnectionError("private-key private-password")
    assert cache.invalidate_profile_cache(profile_id) == 0
    client.delete.assert_not_called()
    client.scan_iter.side_effect = None
    client.scan_iter.return_value = iter(keys)
    client.delete.side_effect = ConnectionError("private-key private-password")
    assert cache.invalidate_profile_cache(profile_id) == 0
    _assert_logs(caplog, ("scan", "redis_error"), ("delete", "redis_error"))
