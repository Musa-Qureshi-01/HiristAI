"""Restricted read-only Playwright inspection tools and predefined DOM probes."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from hirest_browser.upstream.aihawk.adapted.constants import INVALID_FIELDS_JS, PAGE_CHARS

_SNAPSHOT_JS = """() => {
  const clean = (s) => String(s || '').replace(/\\s+/g, ' ').trim().slice(0, 140);
  const isVisible = (el) => {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 || rect.height > 0 || el.type === 'file';
  };
  const labelFor = (el) => {
    if (el.labels && el.labels[0]) return clean(el.labels[0].innerText);
    const labelledBy = el.getAttribute('aria-labelledby');
    if (labelledBy) {
      const ref = document.getElementById(labelledBy);
      if (ref) return clean(ref.innerText);
    }
    return clean(el.getAttribute('aria-label') || el.placeholder || el.innerText || el.name || el.id);
  };
  const selectorFor = (el) => {
    if (el.id) return '#' + CSS.escape(el.id);
    if (el.name) return `${el.tagName.toLowerCase()}[name="${el.name.replace(/"/g, '\\\\"')}"]`;
    const role = el.getAttribute('role');
    const aria = el.getAttribute('aria-label');
    if (role && aria) return `[role="${role}"][aria-label="${aria.replace(/"/g, '\\\\"')}"]`;
    if (el.getAttribute('data-testid')) return `[data-testid="${el.getAttribute('data-testid')}"]`;
    return '';
  };

  const items = [];
  const query = 'input, select, textarea, button, [role="combobox"], [role="option"], [role="radio"], [role="checkbox"]';
  const els = document.querySelectorAll(query);
  for (const el of els) {
    if (!isVisible(el)) continue;
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || el.getAttribute('role') || tag).toLowerCase();
    if (type === 'hidden') continue;
    const sel = selectorFor(el);
    const entry = {
      tag,
      type,
      selector: sel,
      label: labelFor(el),
      required: Boolean(el.required || el.getAttribute('aria-required') === 'true'),
    };
    if (tag === 'input' || tag === 'textarea') {
      entry.value = clean(el.value);
    }
    if (tag === 'select') {
      entry.options = Array.from(el.options).slice(0, 15).map(o => clean(o.text)).filter(Boolean);
    }
    if (el.getAttribute('aria-expanded') !== null) {
      entry.aria_expanded = el.getAttribute('aria-expanded');
    }
    items.push(entry);
    if (items.length >= 60) break;
  }

  const headings = Array.from(document.querySelectorAll('h1, h2, h3, [role="alert"], .error, .validation-error'))
    .slice(0, 10)
    .map(el => clean(el.innerText))
    .filter(Boolean);

  return {
    url: window.location.href,
    title: clean(document.title),
    headings,
    elements: items,
  };
}"""

_COMPLEXITY_JS = """() => {
  const comboboxes = document.querySelectorAll('[role="combobox"], [aria-haspopup="listbox"]').length;
  const hiddenFiles = Array.from(document.querySelectorAll('input[type="file"]')).filter(el => {
    const st = window.getComputedStyle(el);
    return st.display === 'none' || st.visibility === 'hidden' || el.getAttribute('aria-hidden') === 'true';
  }).length;
  const nextButtons = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"]'))
    .filter(el => /\\b(next|continue|step\\s*2|add another)\\b/i.test(el.innerText || el.value || ''))
    .length;
  const submitButtons = document.querySelectorAll('button[type="submit"], input[type="submit"]').length;
  return { comboboxes, hiddenFiles, nextButtons, submitButtons };
}"""


@dataclass(frozen=True)
class PageComplexity:
    comboboxes: int = 0
    hidden_files: int = 0
    next_buttons: int = 0
    submit_buttons: int = 0

    @property
    def is_complex(self) -> bool:
        return (
            self.comboboxes > 0
            or self.hidden_files > 0
            or self.next_buttons > 0
            or self.submit_buttons > 1
        )


def browser_snapshot(page: Page, *, max_chars: int = 4500) -> str:
    """Return a bounded, structured snapshot of visible interactive elements."""
    try:
        data = page.evaluate(_SNAPSHOT_JS)
        raw = json.dumps(data, ensure_ascii=False)
    except PlaywrightError as exc:
        return json.dumps({"error": f"snapshot_failed: {type(exc).__name__}"})
    if len(raw) > max_chars:
        return raw[:max_chars] + "...[truncated]"
    return raw


def browser_read_text(page: Page, *, selector: str = "body", max_chars: int = PAGE_CHARS) -> str:
    """Read bounded visible text from the page."""
    try:
        loc = page.locator(selector).first
        text = (loc.inner_text(timeout=3000) if loc.count() > 0 else "") or ""
    except PlaywrightError:
        text = ""
    return text.strip()[:max_chars]


def browser_take_screenshot(page: Page) -> str:
    """Capture a bounded PNG screenshot encoded as base64."""
    try:
        raw = page.screenshot(type="png", full_page=False)
        return base64.b64encode(raw).decode("ascii")
    except PlaywrightError:
        return ""


def detect_page_blockers(page: Page) -> tuple[str, str] | None:
    """Detect CAPTCHA, closed postings, or login gates without bypassing them."""
    try:
        body_text = (page.inner_text("body") or "").lower()
    except PlaywrightError:
        return ("broken_page", "Employer page body could not be read.")

    if any(k in body_text for k in ("verify you are human", "g-recaptcha", "hcaptcha", "cf-turnstile")):
        return ("captcha", "CAPTCHA or anti-bot gate detected; candidate action required.")
    if page.locator("iframe[src*='recaptcha'], iframe[src*='hcaptcha'], .g-recaptcha, .cf-turnstile").count() > 0:
        return ("captcha", "CAPTCHA widget detected; candidate action required.")
    if any(k in body_text for k in ("no longer accepting applications", "job is no longer open", "position has been filled")):
        return ("closed", "Job posting appears closed.")
    if "sign in to apply" in body_text or (
        "password" in body_text and "sign in" in body_text and page.locator("input[type='password']").count() > 0
    ):
        return ("login", "Employer site requires candidate sign-in.")
    return None


def extract_invalid_fields(page: Page) -> str:
    """Port of AIHawk _invalid_fields() using reviewed INVALID_FIELDS_JS."""
    try:
        fields = page.evaluate(INVALID_FIELDS_JS)
    except PlaywrightError:
        return ""
    if not isinstance(fields, list):
        return ""
    return "; ".join(str(f) for f in fields if isinstance(f, str) and f.strip())


def count_matching_selectors(page: Page, selector: str) -> int:
    """Port of AIHawk _not_one() DOM count probe without exposing raw eval."""
    if not selector.strip():
        return 0
    try:
        return int(page.evaluate("(sel) => document.querySelectorAll(sel).length", selector))
    except PlaywrightError:
        return -1


def inspect_form_complexity(page: Page) -> PageComplexity:
    """Detect whether the current page has dynamic widgets or multi-step controls."""
    try:
        raw = page.evaluate(_COMPLEXITY_JS)
        return PageComplexity(
            comboboxes=int(raw.get("comboboxes", 0)),
            hidden_files=int(raw.get("hiddenFiles", 0)),
            next_buttons=int(raw.get("nextButtons", 0)),
            submit_buttons=int(raw.get("submitButtons", 0)),
        )
    except PlaywrightError:
        return PageComplexity()
