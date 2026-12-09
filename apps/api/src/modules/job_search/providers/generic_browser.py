"""Read-only DOM rendering of a document fetched by the pinned HTTP transport."""

import asyncio
import os


def browser_enabled() -> bool:
    return os.getenv("JOB_SEARCH_COMPANY_BROWSER_ENABLED", "").lower() in {"1", "true"}


async def _render_document(document: str, timeout: float) -> str:
    try:
        from playwright.async_api import Error, async_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is unavailable.") from exc

    try:
        async with asyncio.timeout(timeout), async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                chromium_sandbox=True, timeout=int(timeout * 1000),
                args=["--disable-background-networking", "--disable-dns-prefetch"],
            )
            try:
                context = await browser.new_context(
                    offline=True, java_script_enabled=False, service_workers="block", accept_downloads=False,
                )
                # No browser requests are permitted. Pagination is fetched by M2.
                await context.route("**/*", lambda route: route.abort())
                page = await context.new_page()
                page.set_default_timeout(int(timeout * 1000))
                policy = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; base-uri \'none\'; form-action \'none\'">'
                await page.set_content(policy + document, wait_until="domcontentloaded")
                rendered = await page.content()
                if len(rendered.encode()) > 2_000_000:
                    raise ValueError("Rendered document exceeds its byte budget.")
                return rendered
            finally:
                await asyncio.wait_for(browser.close(), timeout=2)
    except Error as exc:
        raise RuntimeError("Isolated Chromium rendering failed.") from exc


def render_document(document: str, timeout: float) -> str:
    if not browser_enabled():
        raise RuntimeError("Browser extraction is disabled.")
    return asyncio.run(_render_document(document, timeout))
