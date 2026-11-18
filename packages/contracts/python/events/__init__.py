"""Domain event base class for HiristAI event-driven messaging."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class DomainEvent(BaseModel):
    """
    Base class for all HiristAI domain events.

    Events are published to Redis Streams / Celery and consumed by workers.
    Every event carries a unique ID, aggregate reference, and timestamp so
    consumers can handle duplicates and order events correctly.
    """

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique event UUID")
    event_type: str = Field(..., description="Dot-separated event name, e.g. 'job.discovered'")
    aggregate_id: str = Field(..., description="ID of the domain object this event relates to")
    aggregate_type: str = Field(..., description="Type of aggregate, e.g. 'job', 'application'")
    occurred_at: datetime = Field(default_factory=datetime.utcnow)
    version: int = Field(1, description="Schema version for forward compatibility")
    correlation_id: str | None = Field(None, description="Trace/request ID for distributed tracing")

    model_config = {"populate_by_name": True}
