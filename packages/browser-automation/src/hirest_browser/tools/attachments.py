"""Restricted attachment upload tool enforcing approved document hashes/paths."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page


def browser_upload(
    page: Page,
    *,
    selector: str,
    document_type: str,
    approved_artifacts: dict[str, str],
    timeout_ms: int = 8000,
) -> str:
    """Upload ONLY an approved local artifact path ('resume' or 'cover_letter')."""
    doc_key = document_type.strip().lower()
    file_path = approved_artifacts.get(doc_key)
    if not file_path or not Path(file_path).exists():
        return f"error: no approved local artifact available for document_type='{doc_key}'"

    sel = selector.strip()
    if not sel:
        return "error: selector must not be empty"

    try:
        loc = page.locator(sel).first
        if loc.count() == 0:
            return f"error: upload target not found '{sel}'"

        tag = loc.evaluate("el => el.tagName.toLowerCase()")
        inp_type = (loc.get_attribute("type") or "").lower()
        if tag == "input" and inp_type == "file":
            is_hidden = loc.evaluate(
                "el => window.getComputedStyle(el).display === 'none' || window.getComputedStyle(el).visibility === 'hidden'"
            )
            try:
                loc.set_input_files(file_path, timeout=timeout_ms)
                return f"uploaded approved {doc_key} to {sel}"
            except PlaywrightError:
                if is_hidden:
                    return (
                        f"error: hidden file input '{sel}' refused direct upload; "
                        "use the visible chooser button (e.g. `[aria-labelledby='<label id>'] button`)"
                    )
                raise

        # Hidden file-input chooser button fallback (AIHawk greenhouse.md / apply.py L199-200)
        with page.expect_file_chooser(timeout=timeout_ms) as fc_info:
            loc.click(timeout=timeout_ms)
        fc = fc_info.value
        fc.set_files(file_path)
        return f"uploaded approved {doc_key} via file chooser on {sel}"
    except PlaywrightError as exc:
        return f"error: upload failed ({type(exc).__name__}): {str(exc)[:180]}"
