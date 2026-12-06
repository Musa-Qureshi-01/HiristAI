"""Isolated Playwright browser automation + AIHawk intelligent engine for HiristAI."""

from .agent import (
    AgentBudget,
    FillResult,
    LoopGuard,
    RunPageOutcome,
    ToolRegistry,
    TraceRecorder,
    VerifyOutcome,
    fill_form,
    run_on_page,
    submit_and_verify,
)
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
    "AgentBudget",
    "BrowserSafetyError",
    "DiscoveredField",
    "FillResult",
    "FormInspectionResult",
    "LoopGuard",
    "RunPageOutcome",
    "SubmissionResult",
    "ToolRegistry",
    "TraceRecorder",
    "VerifyOutcome",
    "classify_ats_platform",
    "execute_approved_submission",
    "fill_form",
    "inspect_application_form",
    "run_on_page",
    "submit_and_verify",
    "validate_destination_url",
]
