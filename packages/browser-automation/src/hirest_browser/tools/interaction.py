"""Restricted Playwright interaction tools with approval-boundary guards."""

from __future__ import annotations

import re

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

_SUBMIT_TEXT_RE = re.compile(r"\b(submit(\s+application)?|send\s+application|apply\s+now)\b", re.IGNORECASE)


def _norm_tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", text.lower()) if t and t not in {"the", "a", "an", "is", "are", "to", "for", "of", "in"}}


def _value_matches_approved(candidate: str, allowed: str) -> bool:
    c = candidate.strip().lower()
    a = allowed.strip().lower()
    if not c:
        return True
    if not a:
        return False
    if c == a:
        return True
    # Allow splitting composite full_name into first/last parts
    if c in a.split():
        return True
    return False


def _check_field_bound_value(
    *,
    el_meta: dict[str, str],
    value: str,
    approved_field_map: dict[str, str] | None,
    approved_values: list[str] | None,
) -> tuple[bool, str]:
    """Bind the value being filled to the matching approved field key/label."""
    if not value.strip():
        return True, ""

    if approved_field_map is not None:
        el_id = (el_meta.get("id") or "").strip().lower()
        el_name = (el_meta.get("name") or "").strip().lower()
        el_label = (el_meta.get("label") or "").strip().lower()
        el_tokens = _norm_tokens(f"{el_id} {el_name} {el_label}")

        # 1. Direct key match (id or name)
        for k, allowed in approved_field_map.items():
            kl = k.strip().lower()
            if kl and (kl == el_id or kl == el_name):
                if _value_matches_approved(value, allowed):
                    return True, ""
                return False, (
                    f"blocked: value for field '{k}' does not match its bound approved value."
                )

        # 2. Semantic key/label token overlap match (for opaque ATS IDs like q_12345 with label)
        best_key: str | None = None
        best_score = 0
        for k in approved_field_map:
            ktokens = _norm_tokens(k)
            if not ktokens:
                continue
            overlap = len(ktokens & el_tokens)
            # Also support full_name -> first_name / last_name
            if k.lower() == "full_name" and ({"first", "last", "name"} & el_tokens):
                overlap = max(overlap, 1)
            if overlap > best_score:
                best_score = overlap
                best_key = k

        if best_key is not None and best_score > 0:
            allowed = approved_field_map[best_key]
            if _value_matches_approved(value, allowed):
                return True, ""
            return False, (
                f"blocked: value does not match approved value bound to '{best_key}'."
            )

        return False, (
            f"blocked: target field '{el_label or el_id or el_name}' is not bound to any approved field. "
            "Call finish_form(status='blocked', blocked_by='missing_info')."
        )

    # Legacy fallback when only approved_values list is passed
    if approved_values is not None:
        norm_c = value.strip().lower()
        if any(_value_matches_approved(value, a) for a in approved_values) or norm_c in {"yes", "no", "true", "false"}:
            return True, ""
        return False, (
            "blocked: value is not present in the candidate's approved payload. "
            "Do not fabricate data; call finish_form(status='blocked', blocked_by='missing_info')."
        )
    return True, ""


def browser_click(
    page: Page,
    *,
    selector: str,
    block_submit_clicks: bool = True,
    timeout_ms: int = 8000,
) -> str:
    """Click a non-submit interactive element by CSS/Playwright selector."""
    sel = selector.strip()
    if not sel:
        return "error: selector must not be empty"
    try:
        loc = page.locator(sel).first
        if loc.count() == 0:
            return f"error: element not found for selector '{sel}'"

        if block_submit_clicks:
            meta = loc.evaluate(
                """el => ({
                    tag: el.tagName.toLowerCase(),
                    type: (el.getAttribute('type') || '').toLowerCase(),
                    text: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim()
                })"""
            )
            if meta.get("type") == "submit" or (
                meta.get("tag") in ("button", "input") and _SUBMIT_TEXT_RE.search(meta.get("text", ""))
            ):
                return (
                    "blocked: final submit controls must not be clicked by the agent. "
                    "Call finish_form(status='ready', submit_selector=...) instead."
                )

        loc.click(timeout=timeout_ms)
        return f"clicked: {sel}"
    except PlaywrightError as exc:
        return f"error: click failed ({type(exc).__name__}): {str(exc)[:180]}"


def browser_fill(
    page: Page,
    *,
    selector: str,
    value: str,
    approved_field_map: dict[str, str] | None = None,
    approved_values: list[str] | None = None,
    enforce_approved_payload: bool = True,
    timeout_ms: int = 8000,
) -> str:
    """Fill a text/textarea/email/tel input strictly using field-bound approved candidate values."""
    sel = selector.strip()
    if not sel:
        return "error: selector must not be empty"
    try:
        loc = page.locator(sel).first
        if loc.count() == 0:
            return f"error: element not found for selector '{sel}'"
        meta = loc.evaluate(
            """el => {
                let lbl = '';
                if (el.labels && el.labels[0]) lbl = el.labels[0].innerText || '';
                if (!lbl && el.getAttribute('aria-labelledby')) {
                    const ref = document.getElementById(el.getAttribute('aria-labelledby'));
                    if (ref) lbl = ref.innerText || '';
                }
                return {
                    tag: el.tagName.toLowerCase(),
                    id: el.id || '',
                    name: el.name || '',
                    label: (lbl || el.getAttribute('aria-label') || el.placeholder || '').trim()
                };
            }"""
        )
        if enforce_approved_payload:
            ok_val, err_msg = _check_field_bound_value(
                el_meta=meta,
                value=value,
                approved_field_map=approved_field_map,
                approved_values=approved_values,
            )
            if not ok_val:
                return err_msg

        tag = meta.get("tag", "")
        inp_type = (loc.get_attribute("type") or "").lower()
        if inp_type in ("checkbox", "radio"):
            desired = value.strip().lower() in ("true", "1", "yes", "checked", "on")
            if desired:
                loc.check(timeout=timeout_ms)
            else:
                loc.uncheck(timeout=timeout_ms)
            return f"checked={desired}: {sel}"
        if tag == "select":
            return browser_select(
                page,
                selector=sel,
                value=value,
                approved_field_map=approved_field_map,
                approved_values=approved_values,
                enforce_approved_payload=enforce_approved_payload,
                timeout_ms=timeout_ms,
            )
        loc.fill(value, timeout=timeout_ms)
        return f"filled: {sel}"
    except PlaywrightError as exc:
        return f"error: fill failed ({type(exc).__name__}): {str(exc)[:180]}"


def browser_select(
    page: Page,
    *,
    selector: str,
    value: str,
    approved_field_map: dict[str, str] | None = None,
    approved_values: list[str] | None = None,
    enforce_approved_payload: bool = True,
    timeout_ms: int = 8000,
) -> str:
    """Select an option on a native <select> or an ARIA role='combobox' widget."""
    sel = selector.strip()
    if not sel:
        return "error: selector must not be empty"
    try:
        loc = page.locator(sel).first
        if loc.count() == 0:
            return f"error: element not found for selector '{sel}'"
        meta = loc.evaluate(
            """el => {
                let lbl = '';
                if (el.labels && el.labels[0]) lbl = el.labels[0].innerText || '';
                if (!lbl && el.getAttribute('aria-labelledby')) {
                    const ref = document.getElementById(el.getAttribute('aria-labelledby'));
                    if (ref) lbl = ref.innerText || '';
                }
                return {
                    tag: el.tagName.toLowerCase(),
                    id: el.id || '',
                    name: el.name || '',
                    label: (lbl || el.getAttribute('aria-label') || el.placeholder || '').trim()
                };
            }"""
        )
        if enforce_approved_payload and (approved_field_map is not None or approved_values is not None):
            ok_val, err_msg = _check_field_bound_value(
                el_meta=meta,
                value=value,
                approved_field_map=approved_field_map,
                approved_values=approved_values,
            )
            if not ok_val:
                return err_msg

        tag = meta.get("tag", "")
        if tag == "select":
            try:
                loc.select_option(label=value, timeout=timeout_ms)
            except PlaywrightError:
                loc.select_option(value=value, timeout=timeout_ms)
            return f"selected '{value}' on {sel}"

        # ARIA combobox / custom dropdown support (AIHawk menus.md / greenhouse.md pattern)
        loc.click(timeout=timeout_ms)
        option = page.locator(f"[role='option']:has-text('{value}'), [role='listbox'] >> text={value}").first
        if option.count() > 0:
            option.click(timeout=timeout_ms)
            return f"selected ARIA option '{value}' from {sel}"
        return f"opened combobox '{sel}', but option '{value}' was not immediately visible; inspect with browser_snapshot"
    except PlaywrightError as exc:
        return f"error: select failed ({type(exc).__name__}): {str(exc)[:180]}"


def browser_scroll(
    page: Page,
    *,
    direction: str = "down",
    selector: str | None = None,
    pixels: int = 500,
) -> str:
    """Scroll the page or a specific scrollable container safely without raw JS."""
    delta = abs(int(pixels)) if direction.lower() == "down" else -abs(int(pixels))
    try:
        if selector and selector.strip():
            loc = page.locator(selector.strip()).first
            if loc.count() == 0:
                return f"error: scroll container not found '{selector}'"
            loc.evaluate("(el, dy) => { el.scrollTop += dy; }", delta)
            return f"scrolled container '{selector}' by {delta}px"
        page.evaluate("(dy) => { window.scrollBy(0, dy); }", delta)
        return f"scrolled window by {delta}px"
    except PlaywrightError as exc:
        return f"error: scroll failed ({type(exc).__name__}): {str(exc)[:180]}"
