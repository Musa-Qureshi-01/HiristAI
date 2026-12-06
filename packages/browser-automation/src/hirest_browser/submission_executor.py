"""Isolated Playwright submission executor & confirmation verifier (adapted from AIHawk apply.py)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from .execution_policy import BrowserSafetyError, validate_destination_url


@dataclass(frozen=True)
class SubmissionResult:
    status: str  # SUBMITTED | SUBMISSION_UNCERTAIN | MANUAL_ACTION_REQUIRED | FAILED | DRY_RUN
    blocker_code: str | None = None
    confirmation_url: str = ""
    confirmation_text: str = ""
    error_message: str | None = None
    duration_ms: float = 0.0


def execute_approved_submission(
    *,
    destination_url: str,
    field_values: dict[str, str],
    resume_file_path: str | None = None,
    cover_letter_file_path: str | None = None,
    dry_run: bool = False,
    timeout_ms: int = 30_000,
    allow_localhost_test: bool | None = None,
) -> SubmissionResult:
    """Fill an approved application in an isolated Playwright context and verify submission."""
    started = time.perf_counter()
    safe_url = validate_destination_url(destination_url, allow_localhost_test=allow_localhost_test)
    submit_clicked = False

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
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

            # Check for anti-bot/login gates before filling
            body_low = (page.inner_text("body") or "").lower()
            if any(k in body_low for k in ("verify you are human", "g-recaptcha", "hcaptcha", "cf-turnstile")):
                context.close()
                browser.close()
                return SubmissionResult(
                    status="MANUAL_ACTION_REQUIRED",
                    blocker_code="captcha",
                    error_message="CAPTCHA detected; candidate action required.",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )

            # Fill approved text/select/textarea values deterministically
            for key, val in field_values.items():
                if not val:
                    continue
                loc = page.locator(f"#{key}, [name='{key}']").first
                if loc.count() == 0:
                    continue
                tag = loc.evaluate("el => el.tagName.toLowerCase()")
                if tag == "select":
                    loc.select_option(label=val)
                else:
                    loc.fill(str(val))

            # Attach approved resume/cover letter files if file inputs exist
            if resume_file_path and Path(resume_file_path).exists():
                f_loc = page.locator("input[type='file']").first
                if f_loc.count() > 0:
                    f_loc.set_input_files(resume_file_path)
            if cover_letter_file_path and Path(cover_letter_file_path).exists():
                files_loc = page.locator("input[type='file']")
                if files_loc.count() > 1:
                    files_loc.nth(1).set_input_files(cover_letter_file_path)

            if dry_run:
                context.close()
                browser.close()
                return SubmissionResult(
                    status="DRY_RUN",
                    blocker_code="dry_run",
                    confirmation_url=page.url,
                    confirmation_text="Dry-run completed; submit button not clicked.",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )

            submit_btn = page.locator(
                "button[type='submit'], input[type='submit'], button:has-text('Submit application'), button:has-text('Submit')"
            ).first
            if submit_btn.count() == 0:
                context.close()
                browser.close()
                return SubmissionResult(
                    status="MANUAL_ACTION_REQUIRED",
                    blocker_code="never_clicked",
                    error_message="Submit button not found on form.",
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )

            submit_clicked = True
            submit_btn.click(timeout=10_000)
            page.wait_for_load_state("domcontentloaded", timeout=15_000)
            final_url = page.url
            final_text = (page.inner_text("body") or "")[:1000]
            final_low = final_text.lower()
            context.close()
            browser.close()

            if any(k in final_low for k in ("thank you", "application received", "submitted", "confirmation")) or "/confirmation" in final_url.lower():
                return SubmissionResult(
                    status="SUBMITTED",
                    confirmation_url=final_url,
                    confirmation_text=final_text,
                    duration_ms=(time.perf_counter() - started) * 1000.0,
                )
            return SubmissionResult(
                status="SUBMISSION_UNCERTAIN",
                blocker_code="uncertain",
                confirmation_url=final_url,
                confirmation_text=final_text,
                error_message="Submit clicked but confirmation text/URL was not definitive.",
                duration_ms=(time.perf_counter() - started) * 1000.0,
            )
    except PlaywrightError as exc:
        return SubmissionResult(
            status="SUBMISSION_UNCERTAIN" if submit_clicked else "FAILED",
            blocker_code="broken_page",
            error_message=f"Browser execution error: {type(exc).__name__}",
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
