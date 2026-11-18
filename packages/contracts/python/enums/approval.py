"""Approval status enumeration for the human-in-the-loop approval workflow."""

from enum import StrEnum


class ApprovalStatus(StrEnum):
    """Status of a user approval request (e.g. approve before auto-applying)."""

    PENDING = "pending"
    """Awaiting user action."""

    APPROVED = "approved"
    """User approved the action."""

    REJECTED = "rejected"
    """User rejected the action."""

    EXPIRED = "expired"
    """Approval window elapsed without a decision; treated as rejected."""

    SKIPPED = "skipped"
    """Auto-approved because user has enabled automatic approval for this job type."""
