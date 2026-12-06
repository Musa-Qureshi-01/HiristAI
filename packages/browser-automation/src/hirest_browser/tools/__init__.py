"""Restricted in-process Playwright tools replacing external browser MCP."""

from .attachments import browser_upload
from .inspection import (
    PageComplexity,
    browser_read_text,
    browser_snapshot,
    browser_take_screenshot,
    count_matching_selectors,
    detect_page_blockers,
    extract_invalid_fields,
    inspect_form_complexity,
)
from .interaction import browser_click, browser_fill, browser_scroll, browser_select

__all__ = [
    "PageComplexity",
    "browser_click",
    "browser_fill",
    "browser_read_text",
    "browser_scroll",
    "browser_select",
    "browser_snapshot",
    "browser_take_screenshot",
    "browser_upload",
    "count_matching_selectors",
    "detect_page_blockers",
    "extract_invalid_fields",
    "inspect_form_complexity",
]
