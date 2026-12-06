"""Typed Playwright tool registry for the AIHawk execution loop."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from playwright.sync_api import Page

from hirest_browser.agent.context_manager import frame_untrusted_page_text
from hirest_browser.tools import (
    browser_click,
    browser_fill,
    browser_read_text,
    browser_scroll,
    browser_select,
    browser_snapshot,
    browser_take_screenshot,
    browser_upload,
)
from hirest_browser.upstream.aihawk.adapted.constants import FINISH_TOOL

BROWSER_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "browser_snapshot",
            "description": "Inspect visible interactive form elements, labels, selectors, and alerts on the current page.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_read_text",
            "description": "Read bounded visible text from the current page or a specific CSS selector.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "selector": {"type": "string", "description": "CSS selector (default: body)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_fill",
            "description": "Fill an input, textarea, checkbox, or radio field strictly using approved candidate values.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["selector", "value"],
                "properties": {
                    "selector": {"type": "string"},
                    "value": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_select",
            "description": "Select an option in a native <select> or ARIA role='combobox' dropdown.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["selector", "value"],
                "properties": {
                    "selector": {"type": "string"},
                    "value": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_click",
            "description": "Click a non-submit control (e.g. combobox toggle, 'Add another', 'Next', or upload chooser button).",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["selector"],
                "properties": {
                    "selector": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_upload",
            "description": "Upload the candidate's pre-approved resume or cover_letter document to a file input or chooser button.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["selector", "document_type"],
                "properties": {
                    "selector": {"type": "string"},
                    "document_type": {"type": "string", "enum": ["resume", "cover_letter"]},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_scroll",
            "description": "Scroll the window or a scrollable container up or down.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "direction": {"type": "string", "enum": ["down", "up"]},
                    "selector": {"type": "string"},
                    "pixels": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_take_screenshot",
            "description": "Capture a screenshot of the current viewport for visual inspection.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {},
            },
        },
    },
]


@dataclass
class ToolRegistry:
    """Dispatches restricted Playwright tool calls while enforcing approval & read-only policies."""

    page: Page
    approved_field_map: dict[str, str] | None = None
    approved_values: list[str] = field(default_factory=list)
    approved_artifacts: dict[str, str] = field(default_factory=dict)
    allow_writes: bool = True
    enforce_approved_payload: bool = True
    block_submit_clicks: bool = True
    latest_screenshot_b64: str = ""

    def tool_schemas(self, *, include_finish: bool = True) -> list[dict[str, Any]]:
        if include_finish:
            return [*BROWSER_TOOLS, FINISH_TOOL]
        return list(BROWSER_TOOLS)

    def execute(self, name: str, args: dict[str, Any]) -> str:
        if name == "browser_snapshot":
            return frame_untrusted_page_text("browser_snapshot", browser_snapshot(self.page))

        if name == "browser_read_text":
            sel = str(args.get("selector") or "body")
            return frame_untrusted_page_text("browser_read_text", browser_read_text(self.page, selector=sel))

        if name == "browser_scroll":
            return browser_scroll(
                self.page,
                direction=str(args.get("direction") or "down"),
                selector=args.get("selector"),
                pixels=int(args.get("pixels") or 500),
            )

        if name == "browser_take_screenshot":
            b64 = browser_take_screenshot(self.page)
            self.latest_screenshot_b64 = b64
            return json.dumps({"screenshot_captured": bool(b64), "bytes_b64": len(b64)})

        if not self.allow_writes:
            return f"blocked: tool '{name}' is disabled in read-only inspection mode."

        if name == "browser_fill":
            return browser_fill(
                self.page,
                selector=str(args.get("selector") or ""),
                value=str(args.get("value") or ""),
                approved_field_map=self.approved_field_map,
                approved_values=self.approved_values,
                enforce_approved_payload=self.enforce_approved_payload,
            )

        if name == "browser_select":
            return browser_select(
                self.page,
                selector=str(args.get("selector") or ""),
                value=str(args.get("value") or ""),
                approved_field_map=self.approved_field_map,
                approved_values=self.approved_values,
                enforce_approved_payload=self.enforce_approved_payload,
            )

        if name == "browser_click":
            return browser_click(
                self.page,
                selector=str(args.get("selector") or ""),
                block_submit_clicks=self.block_submit_clicks,
            )

        if name == "browser_upload":
            return browser_upload(
                self.page,
                selector=str(args.get("selector") or ""),
                document_type=str(args.get("document_type") or "resume"),
                approved_artifacts=self.approved_artifacts,
            )

        return f"error: unknown tool '{name}'"
