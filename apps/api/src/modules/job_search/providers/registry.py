"""Provider registry mapping provider_type strings to concrete adapters."""

from __future__ import annotations

from .ashby import AshbyProvider
from .contracts import JobProvider
from .generic_career import GenericCareerProvider
from .greenhouse import GreenhouseProvider
from .jobspy_provider import JobSpyProvider
from .lever import LeverProvider
from .remote_feeds import (
    HimalayasProvider,
    JobicyProvider,
    RemoteOKProvider,
    WeWorkRemotelyProvider,
)

_REGISTRY: dict[str, type] = {
    "greenhouse": GreenhouseProvider,
    "lever": LeverProvider,
    "ashby": AshbyProvider,
    "jobspy": JobSpyProvider,
    GenericCareerProvider.provider_type: GenericCareerProvider,
}

# Offline-only until source staging, application evidence and release are approved.
_REMOTE_FEED_REGISTRY: dict[str, type] = {
    adapter.provider_type: adapter
    for adapter in (HimalayasProvider, JobicyProvider, RemoteOKProvider, WeWorkRemotelyProvider)
}
REMOTE_FEED_TYPES = frozenset(_REMOTE_FEED_REGISTRY)


def get_remote_feed_provider(provider_type: str, *, fixture_transport=None) -> JobProvider:
    """Instantiate an isolated remote-feed adapter for offline validation."""
    cls = _REMOTE_FEED_REGISTRY.get(provider_type.lower())
    if cls is None:
        raise ValueError(f"Unsupported remote feed provider type: {provider_type!r}")
    return cls(fixture_transport=fixture_transport)


def get_live_remote_feed_provider(provider_type: str, *, india_targeted: bool = False) -> JobProvider:
    """Explicit public-feed collection, independent of generic ingestion."""
    from ..discovery.remote_release import pilot_flags

    if not pilot_flags().live_collection_requested or pilot_flags().offline_pilot_requested:
        raise ValueError("Live remote collection is disabled.")
    if india_targeted and provider_type not in {"himalayas", "jobicy"}:
        raise ValueError("India-targeted search is unsupported for this feed.")
    return _REMOTE_FEED_REGISTRY[provider_type](live=True, india_targeted=india_targeted)


def get_provider(provider_type: str) -> JobProvider:
    """Instantiate a JobProvider by configured provider_type."""
    if provider_type.lower() in REMOTE_FEED_TYPES:
        raise ValueError("Remote feed collection is disabled pending release approval.")
    cls = _REGISTRY.get(provider_type.lower())
    if cls is None:
        raise ValueError(f"Unsupported job provider type: {provider_type!r}")
    return cls()


def get_company_provider(provider_type: str) -> GreenhouseProvider | LeverProvider | AshbyProvider | GenericCareerProvider:
    provider = get_provider(provider_type)
    if not isinstance(provider, (GreenhouseProvider, LeverProvider, AshbyProvider, GenericCareerProvider)):
        raise TypeError("Provider does not support authoritative company snapshots.")
    return provider
