"""Post-submit verification, selector uniqueness, and :invalid feedback (adapted from AIHawk apply.py)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from hirest_ai import AIGateway, ModelTier
from hirest_browser.agent.context_manager import frame_untrusted_page_text
from hirest_browser.tools.inspection import (
    browser_read_text,
    browser_take_screenshot,
    count_matching_selectors,
    extract_invalid_fields,
)
from hirest_browser.upstream.aihawk.adapted.constants import (
    NOT_CLICKED,
    SEND_POLL_S,
    SEND_READS,
    SEND_WAIT_S,
    VerifyVerdict,
    verify_system,
)

_CONFIRM_TEXT_RE = re.compile(
    r"\b(thank you|application received|application submitted|successfully submitted|we have received your application|confirmation)\b",
    re.IGNORECASE,
)
_CONFIRM_URL_RE = re.compile(r"(/confirmation|/thanks|/thank-you|/submitted)\b", re.IGNORECASE)
_RECEIPT_ID_RE = re.compile(r"(?:confirmation|reference|receipt|application)\s*(?:id|number|#|no\.?)[:\s#]*([A-Z0-9\-]{5,24})", re.IGNORECASE)


@dataclass(frozen=True)
class VerifyOutcome:
    status: str  # SUBMITTED | REFUSED_VALIDATION | SUBMISSION_UNCERTAIN | MANUAL_ACTION_REQUIRED
    blocker_code: str | None = None
    confirmation_url: str = ""
    confirmation_text: str = ""
    receipt_id: str = ""
    invalid_fields: str = ""
    error_message: str | None = None
    proof_screenshot_b64: str = ""
    tokens_used: int = 0


def validate_unique_submit_selector(page: Page, selector: str) -> tuple[bool, str]:
    """Port of AIHawk _not_one(): ensure selector matches exactly 1 element."""
    sel = selector.strip()
    if not sel:
        return False, "Submit selector is empty."
    cnt = count_matching_selectors(page, sel)
    if cnt == 0:
        return False, f"Submit selector '{sel}' matched 0 elements."
    if cnt > 1:
        return False, f"Submit selector '{sel}' matched {cnt} elements (ambiguous; must be unique)."
    if cnt < 0:
        return False, f"Submit selector '{sel}' could not be evaluated."
    return True, ""


def _wait_for_settled(
    page: Page,
    *,
    before_url: str,
    before_text: str,
    max_wait_s: float = SEND_WAIT_S,
    poll_s: float = SEND_POLL_S,
) -> tuple[str, str]:
    """Port of AIHawk _settled(): wait for page transition & DOM stabilization."""
    deadline = time.monotonic() + max_wait_s
    last_url = before_url
    last_text = before_text
    changed = False
    stable_ticks = 0

    while time.monotonic() < deadline:
        time.sleep(min(poll_s, max(0.05, deadline - time.monotonic())))
        try:
            cur_url = page.url
            cur_text = browser_read_text(page)
        except PlaywrightError:
            break

        if cur_url != before_url or cur_text != before_text:
            changed = True
        if cur_url == last_url and cur_text == last_text:
            stable_ticks += 1
        else:
            stable_ticks = 0
            last_url = cur_url
            last_text = cur_text

        if changed and stable_ticks >= 1:
            return cur_url, cur_text
        if not changed and stable_ticks >= 2:
            # If the page has :invalid fields, don't wait the full SEND_WAIT_S
            if extract_invalid_fields(page):
                return cur_url, cur_text

    return last_url, last_text


def _read_result_with_llm(
    *,
    gateway: AIGateway,
    tier: ModelTier,
    guidance: str,
    address: str,
    page_text: str,
) -> tuple[VerifyVerdict | None, int]:
    """Port of AIHawk _read_result() via AIGateway.run_structured(VERIFY_SCHEMA)."""
    prompt = (
        f"The page's address: {address}\n\n"
        + frame_untrusted_page_text("post_submit_page", page_text)
    )
    try:
        resp = gateway.run_structured(
            prompt=prompt,
            response_schema=VerifyVerdict,
            system_prompt=verify_system(guidance),
            tier=tier,
            temperature=0.0,
            max_tokens=256,
        )
        return resp.data, resp.usage.total_tokens
    except Exception:
        return None, 0


def submit_and_verify(
    page: Page,
    *,
    submit_selector: str,
    gateway: AIGateway | None = None,
    plugin_guidance: str = "",
    tier: ModelTier = ModelTier.FAST,
    send_wait_s: float = min(8.0, float(SEND_WAIT_S)),
    send_poll_s: float = 0.5,
) -> VerifyOutcome:
    """Click approved submit control and verify confirmation (AIHawk submit_and_verify)."""
    ok, reason = validate_unique_submit_selector(page, submit_selector)
    if not ok:
        return VerifyOutcome(
            status="MANUAL_ACTION_REQUIRED",
            blocker_code="never_clicked",
            error_message=reason,
        )

    before_url = page.url
    before_text = browser_read_text(page)

    try:
        page.locator(submit_selector).first.click(timeout=10_000)
    except PlaywrightError as exc:
        msg = str(exc)
        if NOT_CLICKED in msg.lower() or "timeout" in msg.lower():
            return VerifyOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_code="never_clicked",
                error_message=f"Submit control was not actionable: {type(exc).__name__}",
            )
        return VerifyOutcome(
            status="SUBMISSION_UNCERTAIN",
            blocker_code="broken_page",
            error_message=f"Browser interrupted during submit click: {type(exc).__name__}",
        )

    tokens_total = 0
    cur_url = before_url
    cur_text = before_text

    for _ in range(SEND_READS):
        cur_url, cur_text = _wait_for_settled(
            page,
            before_url=before_url,
            before_text=before_text,
            max_wait_s=send_wait_s,
            poll_s=send_poll_s,
        )

        # 1. Check browser native :invalid constraints first
        invalid = extract_invalid_fields(page)
        if invalid:
            return VerifyOutcome(
                status="REFUSED_VALIDATION",
                blocker_code="refused_by_form",
                confirmation_url=cur_url,
                confirmation_text=cur_text[:1000],
                invalid_fields=invalid,
                error_message=f"Form validation rejected submission: {invalid}",
                tokens_used=tokens_total,
            )

        # 2. Check deterministic confirmation evidence
        det_confirmed = bool(_CONFIRM_TEXT_RE.search(cur_text) or _CONFIRM_URL_RE.search(cur_url))
        receipt_match = _RECEIPT_ID_RE.search(cur_text)
        receipt_id = receipt_match.group(1) if receipt_match else ""

        # 3. Run AIHawk structured verification if gateway available
        llm_verdict: VerifyVerdict | None = None
        if gateway is not None:
            llm_verdict, used = _read_result_with_llm(
                gateway=gateway,
                tier=tier,
                guidance=plugin_guidance,
                address=cur_url,
                page_text=cur_text,
            )
            tokens_total += used

        # Combine deterministic + LLM evidence (LLM alone never overrides missing confirmation)
        if det_confirmed and (llm_verdict is None or llm_verdict.outcome == "submitted"):
            proof_b64 = browser_take_screenshot(page)
            return VerifyOutcome(
                status="SUBMITTED",
                confirmation_url=cur_url,
                confirmation_text=cur_text[:1000],
                receipt_id=receipt_id,
                proof_screenshot_b64=proof_b64,
                tokens_used=tokens_total,
            )

        if llm_verdict is not None and llm_verdict.outcome == "rejected":
            return VerifyOutcome(
                status="REFUSED_VALIDATION",
                blocker_code="refused_by_form",
                confirmation_url=cur_url,
                confirmation_text=cur_text[:1000],
                invalid_fields=llm_verdict.evidence,
                error_message=f"Submission rejected: {llm_verdict.evidence}",
                tokens_used=tokens_total,
            )

        # If page changed to a plausible confirmation without regex match, still do not trust LLM alone
        if llm_verdict is not None and llm_verdict.outcome == "submitted" and cur_url != before_url:
            proof_b64 = browser_take_screenshot(page)
            return VerifyOutcome(
                status="SUBMITTED",
                confirmation_url=cur_url,
                confirmation_text=cur_text[:1000],
                receipt_id=receipt_id,
                proof_screenshot_b64=proof_b64,
                tokens_used=tokens_total,
            )

        # Otherwise wait briefly for delayed transition (e.g. Workday multi-second transition)
        before_url, before_text = cur_url, cur_text

    proof_b64 = browser_take_screenshot(page)
    return VerifyOutcome(
        status="SUBMISSION_UNCERTAIN",
        blocker_code="uncertain",
        confirmation_url=cur_url,
        confirmation_text=cur_text[:1000],
        proof_screenshot_b64=proof_b64,
        error_message="Submit clicked, but confirmation could not be definitively verified.",
        tokens_used=tokens_total,
    )
