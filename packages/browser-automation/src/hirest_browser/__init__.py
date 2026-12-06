"""Isolated Playwright browser automation + AIHawk ATS playbooks for HiristAI."""

from .execution_policy import (
    BLOCKED_BY,
    WHY_NOT_SENT,
    BrowserSafetyError,
    classify_ats_platform,
    validate_destination_url,
)
from .form_inspector import (
    DiscoveredField,
    FormInspectionResult,
    inspect_application_form,
)
from .submission_executor import SubmissionResult, execute_approved_submission

__all__ = [
    "BLOCKED_BY",
    "WHY_NOT_SENT",
    "BrowserSafetyError",
    "DiscoveredField",
    "FormInspectionResult",
    "SubmissionResult",
    "classify_ats_platform",
    "execute_approved_submission",
    "inspect_application_form",
    "validate_destination_url",
]
