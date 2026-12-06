"""AIHawk intelligent agent subsystems adapted for HiristAI."""

from .context_manager import TraceRecorder, keep_latest_picture, redact_trace_text, secrets_in, trim_readings
from .execution_loop import AgentBudget, FillResult, RunPageOutcome, fill_form, patiently_call, run_on_page
from .loop_guard import LoopGuard, detect_call_cycle_repeats
from .result_verifier import VerifyOutcome, submit_and_verify, validate_unique_submit_selector
from .tool_registry import BROWSER_TOOLS, ToolRegistry

__all__ = [
    "BROWSER_TOOLS",
    "AgentBudget",
    "FillResult",
    "LoopGuard",
    "RunPageOutcome",
    "ToolRegistry",
    "TraceRecorder",
    "VerifyOutcome",
    "detect_call_cycle_repeats",
    "fill_form",
    "keep_latest_picture",
    "patiently_call",
    "redact_trace_text",
    "run_on_page",
    "secrets_in",
    "submit_and_verify",
    "trim_readings",
    "validate_unique_submit_selector",
]
