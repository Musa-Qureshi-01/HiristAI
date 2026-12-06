"""Hybrid Playwright submission executor combining deterministic fast-path and AIHawk agent loop."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

from hirest_ai import AIGateway, ModelTier
from hirest_browser.agent.execution_loop import AgentBudget, run_on_page
from hirest_browser.agent.result_verifier import submit_and_verify
from hirest_browser.execution_policy import BrowserSafetyError, launch_chromium, validate_destination_url
from hirest_browser.form_inspector import match_aihawk_plugin
from hirest_browser.tools.inspection import (
    count_matching_selectors,
    detect_page_blockers,
    inspect_form_complexity,
)


@dataclass(frozen=True)
class SubmissionResult:
    status: str  # SUBMITTED | SUBMISSION_UNCERTAIN | MANUAL_ACTION_REQUIRED | FAILED | DRY_RUN
    blocker_code: str | None = None
    confirmation_url: str = ""
    confirmation_text: str = ""
    receipt_id: str = ""
    error_message: str | None = None
    duration_ms: float = 0.0
    execution_mode: str = "deterministic"  # deterministic | intelligent | hybrid_escalated
    agent_steps: int = 0
    tool_calls_count: int = 0
    tokens_used: int = 0
    estimated_cost_usd: float | None = None
    trace_summary: list[dict[str, Any]] = field(default_factory=list)
    proof_screenshot_b64: str = ""


def _resolve_deterministic_submit_selector(page: Page) -> str | None:
    """Find a unique submit selector (matching AIHawk _not_one requirement)."""
    candidates = [
        "button[type='submit']",
        "input[type='submit']",
        "button:has-text('Submit application')",
        "button:has-text('Submit')",
    ]
    for sel in candidates:
        if count_matching_selectors(page, sel) == 1:
            return sel
    return None


def _run_deterministic_fill(
    page: Page,
    *,
    field_values: dict[str, str],
    resume_file_path: str | None,
    cover_letter_file_path: str | None,
) -> tuple[bool, str]:
    """Attempt standard deterministic field fill; return (needs_escalation, reason)."""
    unmapped: list[str] = []
    for key, val in field_values.items():
        if not val:
            continue
        loc = page.locator(f"#{key}, [name='{key}']").first
        if loc.count() == 0:
            unmapped.append(key)
            continue
        tag = loc.evaluate("el => el.tagName.toLowerCase()")
        inp_type = (loc.get_attribute("type") or "").lower()
        if inp_type in ("checkbox", "radio"):
            if str(val).strip().lower() in ("true", "1", "yes", "checked", "on"):
                loc.check()
            else:
                loc.uncheck()
        elif tag == "select":
            loc.select_option(label=str(val))
        else:
            loc.fill(str(val))

    if resume_file_path and Path(resume_file_path).exists():
        f_loc = page.locator("input[type='file']").first
        if f_loc.count() == 0:
            unmapped.append("resume_file")
        else:
            try:
                f_loc.set_input_files(resume_file_path, timeout=4000)
            except PlaywrightError:
                unmapped.append("resume_file_hidden")

    if cover_letter_file_path and Path(cover_letter_file_path).exists():
        files_loc = page.locator("input[type='file']")
        if files_loc.count() > 1:
            files_loc.nth(1).set_input_files(cover_letter_file_path, timeout=4000)

    if unmapped:
        return True, f"Unmapped or hidden fields: {', '.join(unmapped[:5])}"
    return False, ""


def execute_approved_submission(
    *,
    destination_url: str,
    field_values: dict[str, str],
    answers: dict[str, str] | None = None,
    resume_file_path: str | None = None,
    cover_letter_file_path: str | None = None,
    dry_run: bool = False,
    timeout_ms: int = 30_000,
    allow_localhost_test: bool | None = None,
    gateway: AIGateway | None = None,
    use_intelligent: bool | None = None,
    tier: ModelTier = ModelTier.STANDARD,
    budget: AgentBudget | None = None,
) -> SubmissionResult:
    """Execute an approved application using hybrid deterministic + AIHawk intelligent engine."""
    started = time.perf_counter()
    safe_url = validate_destination_url(destination_url, allow_localhost_test=allow_localhost_test)
    plugin = match_aihawk_plugin(safe_url)
    plugin_instructions = plugin.instructions if plugin else ""

    approved_artifacts: dict[str, str] = {}
    if resume_file_path and Path(resume_file_path).exists():
        approved_artifacts["resume"] = resume_file_path
    if cover_letter_file_path and Path(cover_letter_file_path).exists():
        approved_artifacts["cover_letter"] = cover_letter_file_path

    submit_clicked = False

    try:
        with sync_playwright() as p:
            browser = launch_chromium(p)
            context = browser.new_context(java_script_enabled=True, accept_downloads=False)
            page = context.new_page()

            def _route_guard(route):
                try:
                    validate_destination_url(
                        route.request.url, allow_localhost_test=allow_localhost_test
                    )
                    route.continue_()
                except BrowserSafetyError:
                    route.abort()

            page.route("**/*", _route_guard)
            page.goto(safe_url, wait_until="domcontentloaded", timeout=timeout_ms)

            blocker = detect_page_blockers(page)
            if blocker:
                b_code, b_msg = blocker
                context.close()
                browser.close()
                return SubmissionResult(
                    status="MANUAL_ACTION_REQUIRED",
                    blocker_code=b_code,
                    error_message=b_msg,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )

            complexity = inspect_form_complexity(page)
            should_run_intelligent = (
                use_intelligent is True
                or (use_intelligent is None and complexity.is_complex and gateway is not None)
            )

            if should_run_intelligent:
                if gateway is None:
                    context.close()
                    browser.close()
                    return SubmissionResult(
                        status="MANUAL_ACTION_REQUIRED",
                        blocker_code="unsupported",
                        error_message="Complex ATS form requires AIGateway, which is not configured.",
                        duration_ms=(time.perf_counter() - started) * 1000.0,
                    )
                outcome = run_on_page(
                    page,
                    gateway=gateway,
                    destination_url=safe_url,
                    field_values=field_values,
                    answers=answers,
                    approved_artifacts=approved_artifacts,
                    plugin_instructions=plugin_instructions,
                    dry_run=dry_run,
                    tier=tier,
                    budget=budget,
                )
                context.close()
                browser.close()
                return SubmissionResult(
                    status=outcome.status,
                    blocker_code=outcome.blocker_code,
                    confirmation_url=outcome.confirmation_url,
                    confirmation_text=outcome.confirmation_text,
                    receipt_id=outcome.receipt_id,
                    error_message=outcome.error_message,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                    execution_mode="intelligent",
                    agent_steps=outcome.steps,
                    tool_calls_count=outcome.tool_calls_count,
                    tokens_used=outcome.tokens_used,
                    estimated_cost_usd=outcome.estimated_cost_usd,
                    trace_summary=outcome.trace_summary,
                    proof_screenshot_b64=outcome.proof_screenshot_b64,
                )

            # Standard deterministic fast-path
            needs_escalation, _reason = _run_deterministic_fill(
                page,
                field_values=field_values,
                resume_file_path=resume_file_path,
                cover_letter_file_path=cover_letter_file_path,
            )

            submit_sel = _resolve_deterministic_submit_selector(page)
            if (needs_escalation or submit_sel is None) and use_intelligent is None and gateway is not None:
                outcome = run_on_page(
                    page,
                    gateway=gateway,
                    destination_url=safe_url,
                    field_values=field_values,
                    answers=answers,
                    approved_artifacts=approved_artifacts,
                    plugin_instructions=plugin_instructions,
                    dry_run=dry_run,
                    tier=tier,
                    budget=budget,
                )
                context.close()
                browser.close()
                return SubmissionResult(
                    status=outcome.status,
                    blocker_code=outcome.blocker_code,
                    confirmation_url=outcome.confirmation_url,
                    confirmation_text=outcome.confirmation_text,
                    receipt_id=outcome.receipt_id,
                    error_message=outcome.error_message,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                    execution_mode="hybrid_escalated",
                    agent_steps=outcome.steps,
                    tool_calls_count=outcome.tool_calls_count,
                    tokens_used=outcome.tokens_used,
                    estimated_cost_usd=outcome.estimated_cost_usd,
                    trace_summary=outcome.trace_summary,
                    proof_screenshot_b64=outcome.proof_screenshot_b64,
                )

            if dry_run:
                context.close()
                browser.close()
                return SubmissionResult(
                    status="DRY_RUN",
                    blocker_code="dry_run",
                    confirmation_url=page.url,
                    confirmation_text="Dry-run completed; submit button not clicked.",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                    execution_mode="deterministic",
                )

            if submit_sel is None:
                context.close()
                browser.close()
                return SubmissionResult(
                    status="MANUAL_ACTION_REQUIRED",
                    blocker_code="never_clicked",
                    error_message="No unique submit button found on form.",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                    execution_mode="deterministic",
                )

            submit_clicked = True
            sent = submit_and_verify(
                page,
                submit_selector=submit_sel,
                gateway=gateway,
                plugin_guidance=plugin_instructions,
                tier=ModelTier.FAST,
            )

            # Escalate to intelligent recovery if form refused validation and gateway is available
            if sent.status == "REFUSED_VALIDATION" and sent.invalid_fields and use_intelligent is None and gateway is not None:
                outcome = run_on_page(
                    page,
                    gateway=gateway,
                    destination_url=safe_url,
                    field_values=field_values,
                    answers=answers,
                    approved_artifacts=approved_artifacts,
                    plugin_instructions=plugin_instructions,
                    dry_run=dry_run,
                    tier=tier,
                    budget=budget,
                )
                context.close()
                browser.close()
                return SubmissionResult(
                    status=outcome.status,
                    blocker_code=outcome.blocker_code,
                    confirmation_url=outcome.confirmation_url,
                    confirmation_text=outcome.confirmation_text,
                    receipt_id=outcome.receipt_id,
                    error_message=outcome.error_message,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                    execution_mode="hybrid_escalated",
                    agent_steps=outcome.steps,
                    tool_calls_count=outcome.tool_calls_count,
                    tokens_used=outcome.tokens_used + sent.tokens_used,
                    estimated_cost_usd=outcome.estimated_cost_usd,
                    trace_summary=outcome.trace_summary,
                    proof_screenshot_b64=outcome.proof_screenshot_b64,
                )

            context.close()
            browser.close()
            final_status = "MANUAL_ACTION_REQUIRED" if sent.status == "REFUSED_VALIDATION" else sent.status
            return SubmissionResult(
                status=final_status,
                blocker_code=sent.blocker_code,
                confirmation_url=sent.confirmation_url,
                confirmation_text=sent.confirmation_text,
                receipt_id=sent.receipt_id,
                error_message=sent.error_message,
                duration_ms=(time.perf_counter() - started) * 1000.0,
                execution_mode="deterministic",
                tokens_used=sent.tokens_used,
                proof_screenshot_b64=sent.proof_screenshot_b64,
            )
    except PlaywrightError as exc:
        return SubmissionResult(
            status="SUBMISSION_UNCERTAIN" if submit_clicked else "FAILED",
            blocker_code="broken_page",
            error_message=f"Browser execution error: {type(exc).__name__}",
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
