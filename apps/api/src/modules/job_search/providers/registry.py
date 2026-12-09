"""Provider registry mapping provider_type strings to concrete adapters."""

from __future__ import annotations

from .ashby import AshbyProvider
from .contracts import JobProvider
from .generic_career import GenericCareerProvider
from .greenhouse import GreenhouseProvider
from .jobspy_provider import JobSpyProvider
from .lever import LeverProvider

_REGISTRY: dict[str, type] = {
    "greenhouse": GreenhouseProvider,
    "lever": LeverProvider,
    "ashby": AshbyProvider,
    "jobspy": JobSpyProvider,
    GenericCareerProvider.provider_type: GenericCareerProvider,
}


def get_provider(provider_type: str) -> JobProvider:
    """Instantiate a JobProvider by configured provider_type."""
    cls = _REGISTRY.get(provider_type.lower())
    if cls is None:
        raise ValueError(f"Unsupported job provider type: {provider_type!r}")
    return cls()


def get_company_provider(provider_type: str) -> GreenhouseProvider | LeverProvider | AshbyProvider | GenericCareerProvider:
    provider = get_provider(provider_type)
    if not isinstance(provider, (GreenhouseProvider, LeverProvider, AshbyProvider, GenericCareerProvider)):
        raise TypeError("Provider does not support authoritative company snapshots.")
    return provider
