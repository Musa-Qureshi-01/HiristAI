"""Read-only Playwright form inspector paired with AIHawk ATS plugin matching."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from .execution_policy import (
    BrowserSafetyError,
    classify_ats_platform,
    launch_chromium,
    validate_destination_url,
)
from .tools.inspection import detect_page_blockers, inspect_form_complexity
from .upstream.aihawk.plugins import Plugin, load_plugins


@dataclass(frozen=True)
class DiscoveredField:
    field_key: str
    label: str
    field_type: str  # text | email | tel | textarea | select | file | checkbox | radio
    required: bool
    options: list[str] = field(default_factory=list)
    sensitive_category: str | None = None


@dataclass(frozen=True)
class FormInspectionResult:
    destination_url: str
    ats_platform: str
    plugin_name: str | None
    form_schema_hash: str
    fields: list[DiscoveredField]
    blocker_code: str | None = None
    error_message: str | None = None
    is_complex: bool = False
    complexity_reasons: list[str] = field(default_factory=list)


_AIHAWK_PLUGINS_DIR = Path(__file__).resolve().parent / "upstream" / "aihawk" / "plugins"


def match_aihawk_plugin(url: str) -> Plugin | None:
    try:
        plugins = load_plugins(_AIHAWK_PLUGINS_DIR)
        for p in plugins:
            if not p.always and p.matches(url):
                return p
    except (OSError, ValueError):
        return None
    return None


def _classify_sensitivity(label: str, key: str) -> str | None:
    txt = f"{label} {key}".lower()
    if any(k in txt for k in ("authorization", "visa", "sponsor", "citizen", "eligible to work")):
        return "work_authorization"
    if any(k in txt for k in ("salary", "compensation", "expected pay", "ctc")):
        return "compensation"
    if any(k in txt for k in ("gender", "race", "ethnicity", "veteran", "disability")):
        return "eeoc_demographic"
    if any(k in txt for k in ("notice period", "start date", "availability")):
        return "availability"
    return None


def inspect_application_form(
    url: str,
    *,
    timeout_ms: int = 20_000,
    allow_localhost_test: bool | None = None,
) -> FormInspectionResult:
    """Inspect an employer application form read-only without submitting or uploading."""
    safe_url = validate_destination_url(url, allow_localhost_test=allow_localhost_test)
    plugin = match_aihawk_plugin(safe_url)
    target_url = plugin.form_url(safe_url) if plugin else safe_url
    ats_platform = plugin.name if plugin else classify_ats_platform(safe_url)

    try:
        with sync_playwright() as p:
            browser = launch_chromium(p)
            context = browser.new_context(
                java_script_enabled=True,
                accept_downloads=False,
            )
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
            page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)

            blocker = detect_page_blockers(page)
            if blocker:
                b_code, b_msg = blocker
                context.close()
                browser.close()
                return FormInspectionResult(
                    destination_url=target_url,
                    ats_platform=ats_platform,
                    plugin_name=plugin.name if plugin else None,
                    form_schema_hash="",
                    fields=[],
                    blocker_code=b_code,
                    error_message=b_msg,
                )

            complexity = inspect_form_complexity(page)
            complexity_reasons: list[str] = []
            if complexity.comboboxes:
                complexity_reasons.append(f"{complexity.comboboxes} ARIA combobox(es)")
            if complexity.hidden_files:
                complexity_reasons.append(f"{complexity.hidden_files} hidden file input(s)")
            if complexity.next_buttons:
                complexity_reasons.append(f"{complexity.next_buttons} multi-step/repeating button(s)")
            if complexity.submit_buttons > 1:
                complexity_reasons.append(f"{complexity.submit_buttons} submit buttons")

            raw_fields = page.evaluate(
                """() => {
                    const out = [];
                    const seen = new Set();
                    const els = document.querySelectorAll("input, select, textarea, [role='combobox']");
                    for (const el of els) {
                        const role = (el.getAttribute("role") || "").toLowerCase();
                        const type = role === "combobox"
                            ? "combobox"
                            : (el.getAttribute("type") || el.tagName.toLowerCase()).toLowerCase();
                        if (["hidden", "submit", "button", "reset"].includes(type)) continue;
                        const id = el.id || el.name || el.getAttribute("data-field-key") || "";
                        if (!id || seen.has(id)) continue;
                        seen.add(id);
                        let label = "";
                        if (el.id) {
                            const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                            if (lbl) label = lbl.innerText.trim();
                        }
                        if (!label && el.getAttribute("aria-labelledby")) {
                            const ref = document.getElementById(el.getAttribute("aria-labelledby"));
                            if (ref) label = ref.innerText.trim();
                        }
                        if (!label) {
                            label = el.getAttribute("aria-label") || el.getAttribute("placeholder") || el.name || id;
                        }
                        const req = el.required || el.getAttribute("aria-required") === "true" || label.endsWith("*");
                        const options = el.tagName.toLowerCase() === "select"
                            ? Array.from(el.options).map(o => o.text.trim()).filter(Boolean)
                            : [];
                        out.push({ field_key: id, label, field_type: type, required: !!req, options });
                    }
                    return out;
                }"""
            )
            context.close()
            browser.close()
    except PlaywrightError as exc:
        return FormInspectionResult(
            destination_url=target_url,
            ats_platform=ats_platform,
            plugin_name=plugin.name if plugin else None,
            form_schema_hash="",
            fields=[],
            blocker_code="broken_page",
            error_message=f"Form inspection failed: {type(exc).__name__}",
        )

    fields = [
        DiscoveredField(
            field_key=f["field_key"],
            label=f["label"],
            field_type=f["field_type"],
            required=bool(f["required"]),
            options=list(f.get("options") or []),
            sensitive_category=_classify_sensitivity(f["label"], f["field_key"]),
        )
        for f in raw_fields
    ]
    schema_hash = hashlib.sha256(
        json.dumps([f.__dict__ for f in fields], sort_keys=True).encode("utf-8")
    ).hexdigest()

    return FormInspectionResult(
        destination_url=target_url,
        ats_platform=ats_platform,
        plugin_name=plugin.name if plugin else None,
        form_schema_hash=schema_hash,
        fields=fields,
        is_complex=complexity.is_complex,
        complexity_reasons=complexity_reasons,
    )
