"""Operator contracts for the existing company directory."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class CompanyEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    careers_url: str | None = Field(default=None, max_length=1024)
    region: str | None = Field(default=None, max_length=64)
    sectors: list[str] = Field(default_factory=list, max_length=32)
    accepts_india_applicants: bool = False
    relocation_available: bool = False
    enabled: bool = True
    notes: str | None = Field(default=None, max_length=4000)
    provider_type: Literal["greenhouse", "lever", "ashby", "generic_career"] | None = None
    board_token_or_url: str | None = Field(default=None, max_length=1024)
    source_enabled: bool = False
    clear_source: bool = False
    metadata_only: bool | None = None


class CompanyVerification(BaseModel):
    official_domain_reference: str | None = Field(default=None, min_length=1, max_length=512)
    permission_reference: str | None = Field(default=None, min_length=1, max_length=512)
    ats_api_allowed: bool = False
    india_technical_only: bool | None = None
    generic_extraction: dict | None = None
    ai_recovery_allowed: bool = False
    expected_configuration_version: int | None = Field(default=None, ge=1)


class CompanyView(BaseModel):
    id: UUID
    name: str
    normalized_name: str
    domain: str | None
    registry_domain_configured: bool = False
    careers_url: str | None
    region: str | None
    sectors: list[str]
    accepts_india_applicants: bool
    relocation_available: bool
    enabled: bool
    notes: str | None
    career_source_status: str
    career_validation: dict | None
    source_id: UUID | None = None
    provider_type: str | None = None
    board_token_or_url: str | None = None
    source_enabled: bool = False
    configuration_version: int | None = None
    source_eligible: bool = False
    india_technical_only: bool = False
    metadata_only: bool = False
