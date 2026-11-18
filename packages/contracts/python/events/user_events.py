"""User lifecycle domain events."""

from __future__ import annotations

from pydantic import EmailStr, Field

from . import DomainEvent


class UserCreated(DomainEvent):
    """Fired after a new user is created via Clerk webhook."""

    event_type: str = "user.created"
    aggregate_type: str = "user"

    user_id: str
    clerk_id: str
    email: EmailStr
    full_name: str


class UserOnboarded(DomainEvent):
    """
    Fired when a user completes the onboarding flow
    (profile filled in, resume uploaded, job preferences set).
    Downstream: workers/job_discovery begins searching for matching jobs.
    """

    event_type: str = "user.onboarded"
    aggregate_type: str = "user"

    user_id: str
    target_roles: list[str] = Field(default_factory=list)
    target_locations: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class UserProfileUpdated(DomainEvent):
    """Fired when a user updates their candidate profile preferences."""

    event_type: str = "user.profile_updated"
    aggregate_type: str = "user"

    user_id: str
    changed_fields: list[str] = Field(default_factory=list, description="Names of fields that changed")
