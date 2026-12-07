"""Tenant-isolated Redis cache for Career Analytics (TASK-09D)."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any
from uuid import UUID


def _redis_client():
    url = os.getenv("REDIS_BROKER_URL") or os.getenv("REDIS_URL")
    if not url:
        return None
    try:
        import redis

        return redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
    except Exception:  # noqa: BLE001
        return None


def make_cache_key(profile_id: UUID, scope: str, params: dict[str, Any], version: str) -> str:
    raw = json.dumps(params, sort_keys=True, default=str)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"analytics:{profile_id}:{version}:{scope}:{digest}"


def get_cached_json(key: str) -> dict | None:
    client = _redis_client()
    if client is None:
        return None
    try:
        val = client.get(key)
        return json.loads(val) if val else None
    except Exception:  # noqa: BLE001
        return None


def set_cached_json(key: str, data: dict, ttl_seconds: int = 120) -> None:
    client = _redis_client()
    if client is None:
        return
    try:
        client.setex(key, ttl_seconds, json.dumps(data, default=str))
    except Exception:  # noqa: BLE001
        return


def invalidate_profile_cache(profile_id: UUID) -> int:
    client = _redis_client()
    if client is None:
        return 0
    try:
        keys = list(client.scan_iter(match=f"analytics:{profile_id}:*", count=100))
        return int(client.delete(*keys)) if keys else 0
    except Exception:  # noqa: BLE001
        return 0
