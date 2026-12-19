"""Bounded JSON fixture messages for the isolated remote-feed worker pilot."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from uuid import UUID

import httpx
from hiristai_database.remote_feed_models import (
    RemoteFeedCheckpoint,
    RemoteFeedRun,
    RemoteFeedSource,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..providers.registry import get_remote_feed_provider
from ..providers.remote_feeds import MAX_BYTES, validate_feed_cursor
from ..verification.jobspy_evidence import PageFixture
from ..verification.remote_evidence import MAX_PAGE_BYTES
from ..verification.remote_verification import RemoteFeedVerification
from .remote_execution import (
    CheckpointExpectation,
    RemoteFeedExecution,
    expected_checkpoint,
)
from .remote_release import RemoteSourceId


class FeedPageFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: RemoteSourceId
    run_id: UUID
    configuration_version: int = Field(strict=True, ge=1)
    traversal_id: UUID | None = None
    cursor: str | None = None
    pages_committed: int = Field(default=0, strict=True, ge=0)
    status_code: int = Field(default=200, strict=True, ge=100, le=599)
    content_type: str = Field(min_length=1, max_length=128)
    body: str = Field(max_length=MAX_BYTES)
    retry_after: str | None = Field(default=None, max_length=128)

    @field_validator("cursor")
    @classmethod
    def valid_cursor(cls, value):
        return validate_feed_cursor(value)

    @model_validator(mode="after")
    def valid_fixture(self):
        if len(self.body.encode("utf-8")) > MAX_BYTES:
            raise ValueError("Fixture body exceeds byte limit.")
        if self.traversal_id is None and (self.cursor is not None or self.pages_committed != 0):
            raise ValueError("A continuation requires a traversal ID.")
        if self.cursor is not None and self.pages_committed == 0:
            raise ValueError("A continuation requires a committed page.")
        if self.source_id in {"remoteok", "weworkremotely"} and self.cursor is not None:
            raise ValueError("This feed does not support cursor continuation.")
        if any(ord(char) < 32 or ord(char) == 127 for char in self.content_type + (self.retry_after or "")):
            raise ValueError("Invalid fixture headers.")
        return self

    def checkpoint(self):
        return CheckpointExpectation(self.traversal_id, self.cursor, self.pages_committed)


class FeedPageBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pages: list[FeedPageFixture] = Field(max_length=4)

    @model_validator(mode="after")
    def distinct_sources(self):
        if len({page.source_id for page in self.pages}) != len(self.pages):
            raise ValueError("Supply at most one page per source.")
        if len({page.run_id for page in self.pages}) != len(self.pages):
            raise ValueError("Fixture run IDs must be distinct.")
        return self


class VerificationPageFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=1024)
    body: str = Field(default="", max_length=MAX_PAGE_BYTES)
    status: int | None = Field(default=200, strict=True, ge=100, le=599)
    content_type: str = Field(default="text/html", max_length=128)
    redirects: list[str] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def bounded_page(self):
        if len(self.body.encode("utf-8")) > MAX_PAGE_BYTES or any(len(url) > 1024 for url in self.redirects):
            raise ValueError("Fixture verification page exceeds limits.")
        return self

    def page(self):
        return PageFixture(self.url, self.body, self.status, self.content_type, tuple(self.redirects))


class VerificationFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: RemoteSourceId
    observation_id: UUID
    source_run_id: UUID
    configuration_version: int = Field(strict=True, ge=1)
    listing: VerificationPageFixture | None = None
    employer: VerificationPageFixture | None = None
    application: VerificationPageFixture | None = None
    employer_hosts: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("employer_hosts")
    @classmethod
    def valid_hosts(cls, hosts):
        if any(len(host) > 255 or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host) for host in hosts):
            raise ValueError("Expected exact fixture hostnames.")
        return hosts


def run_fixture_page(sessions, page: FeedPageFixture, *, clock=None):
    """Build a mock responder for exactly the supplied source page."""
    adapter = get_remote_feed_provider(page.source_id)
    expected = httpx.URL(adapter.page_url(page.cursor))

    def respond(request):
        if (request.method != "GET" or request.headers.get("host") != expected.host
                or request.url.raw_path != expected.raw_path):
            raise httpx.RequestError("Unexpected fixture request.")
        headers = {"Content-Type": page.content_type}
        if page.retry_after is not None:
            headers["Retry-After"] = page.retry_after
        return httpx.Response(page.status_code, content=page.body.encode("utf-8"), headers=headers)

    execution = RemoteFeedExecution(sessions, **({"clock": clock} if clock else {}))
    return execution.run_fixture_page(
        page.source_id, page.run_id, expected_version=page.configuration_version,
        checkpoint_expectation=page.checkpoint(), fixture_transport=httpx.MockTransport(respond),
    )


def verify_fixture(sessions, fixture: VerificationFixture, *, clock=None):
    service = RemoteFeedVerification(sessions, **({"clock": clock} if clock else {}))
    ticket = service.begin(fixture.observation_id)
    if (ticket is None or ticket.source_id != fixture.source_id
            or ticket.source_run_id != fixture.source_run_id
            or ticket.configuration_version != fixture.configuration_version):
        return None
    return service.finish_fixture(
        ticket,
        listing=fixture.listing.page() if fixture.listing else None,
        employer=fixture.employer.page() if fixture.employer else None,
        application=fixture.application.page() if fixture.application else None,
        employer_hosts=frozenset(fixture.employer_hosts),
    )


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def next_due_fixture(sessions, batch: FeedPageBatch, *, now: datetime):
    """Choose one due page; the execution lease rechecks every condition."""
    candidates = []
    with sessions() as db:
        for page in batch.pages:
            source = db.get(RemoteFeedSource, page.source_id)
            if (source is None or not source.offline_enabled
                    or source.configuration_version != page.configuration_version
                    or source.permission_metadata.get("approved_use") != "offline_fixture_only"
                    or db.get(RemoteFeedRun, page.run_id) is not None):
                continue
            if source.next_attempt_at is not None and _aware(source.next_attempt_at) > now:
                continue
            if source.active_run_id and source.lease_expires_at and _aware(source.lease_expires_at) > now:
                continue
            checkpoint = db.get(RemoteFeedCheckpoint, page.source_id)
            if expected_checkpoint(page.source_id, checkpoint, now) != page.checkpoint():
                continue
            last_success = _aware(source.last_success_at) if source.last_success_at else datetime.min.replace(tzinfo=UTC)
            candidates.append((last_success, page.source_id, page))
    return min(candidates, default=(None, None, None))[2]

