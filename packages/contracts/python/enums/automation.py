"""Automation status enumeration for browser-automation service."""

from enum import StrEnum


class AutomationStatus(StrEnum):
    """Current state of a browser-automation task."""

    IDLE = "idle"
    """No task running; worker is available."""

    RUNNING = "running"
    """Task is actively executing (browser open, interacting with ATS)."""

    PAUSED = "paused"
    """Task execution has been paused, e.g. awaiting CAPTCHA resolution."""

    ERROR = "error"
    """Task failed with an unrecoverable error."""

    COMPLETED = "completed"
    """Task finished successfully."""

    CANCELLED = "cancelled"
    """Task was cancelled before completion."""
