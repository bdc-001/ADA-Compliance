"""
Agent A: The Scout (Navigation & Vision)
==========================================
Role: The "Eyes." Controls the headless browser (Playwright).
Task: Renders the page, handles popups, takes screenshots, dumps DOM.
Tools: Playwright (sync API in thread), BeautifulSoup.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from backend.models import ElementCoordinate, ScanState, ScanStatus, ScoutData

logger = logging.getLogger("complianceguard.scout")

SCREENSHOT_DIR = Path(os.getenv("SCREENSHOT_DIR", "./screenshots"))
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

# Thread pool for running sync Playwright in a background thread
_executor = ThreadPoolExecutor(max_workers=2)


def _try_dismiss_cookie_modal_sync(page) -> bool:
    """Attempt to find and click common cookie/consent modals (sync)."""
    cookie_selectors = [
        "button:has-text('Accept')",
        "button:has-text('Accept All')",
        "button:has-text('Accept Cookies')",
        "button:has-text('I Agree')",
        "button:has-text('Got it')",
        "button:has-text('OK')",
        "button:has-text('Allow')",
        "button:has-text('Allow All')",
        "button:has-text('Consent')",
        "[id*='cookie'] button",
        "[class*='cookie'] button",
        "[id*='consent'] button",
        "[class*='consent'] button",
        "[id*='gdpr'] button",
        "[class*='gdpr'] button",
        "[aria-label*='cookie' i] button",
        "[aria-label*='accept' i]",
    ]

    for selector in cookie_selectors:
        try:
            element = page.locator(selector).first
            if element.is_visible(timeout=500):
                element.click(timeout=1000)
                logger.info(f"Dismissed cookie modal via: {selector}")
                page.wait_for_timeout(500)
                return True
        except Exception:
            continue
    return False


def _extract_element_info_sync(page) -> dict:
    """Extract counts and coordinates of key elements from the page (sync)."""
    return page.evaluate("""
    () => {
        const images = document.querySelectorAll('img');
        const forms = document.querySelectorAll('form');
        const links = document.querySelectorAll('a');
        const buttons = document.querySelectorAll('button, [role="button"], input[type="submit"]');
        const videos = document.querySelectorAll('video, iframe[src*="youtube"], iframe[src*="vimeo"]');
        const inputs = document.querySelectorAll('input, select, textarea');

        const getCoords = (el, index) => {
            const rect = el.getBoundingClientRect();
            const attrs = {};
            for (const attr of el.attributes) {
                attrs[attr.name] = attr.value;
            }
            return {
                selector: el.id ? '#' + el.id : (el.className ? el.tagName.toLowerCase() + '.' + el.className.split(' ')[0] : el.tagName.toLowerCase() + ':nth-of-type(' + (index + 1) + ')'),
                tag: el.tagName.toLowerCase(),
                x: rect.x,
                y: rect.y,
                width: rect.width,
                height: rect.height,
                visible: rect.width > 0 && rect.height > 0,
                attributes: attrs
            };
        };

        const elements = [];
        images.forEach((el, i) => elements.push(getCoords(el, i)));
        buttons.forEach((el, i) => elements.push(getCoords(el, i)));
        inputs.forEach((el, i) => elements.push(getCoords(el, i)));

        return {
            images_found: images.length,
            forms_found: forms.length,
            links_found: links.length,
            buttons_found: buttons.length,
            videos_found: videos.length,
            elements: elements
        };
    }
    """)


def _run_scout_sync(target_url: str, session_id: str) -> ScoutData:
    """
    Run the Scout synchronously in a background thread.
    Uses Playwright's sync API to avoid event loop conflicts with FastAPI.
    """
    from playwright.sync_api import sync_playwright

    scout_data = ScoutData()
    start_time = time.time()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)

        # ── DESKTOP SCAN (1920x1080) ───────────────────────────────
        desktop_ctx = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        desktop_page = desktop_ctx.new_page()

        try:
            desktop_page.goto(target_url, wait_until="networkidle", timeout=30000)
        except Exception as e:
            logger.warning(f"networkidle timeout, falling back: {e}")
            try:
                desktop_page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
            except Exception as e2:
                scout_data.errors.append(f"Failed to load page: {str(e2)}")
                browser.close()
                return scout_data

        # Wait for page stabilization
        desktop_page.wait_for_timeout(2000)

        # Handle cookie modals
        cookie_handled = _try_dismiss_cookie_modal_sync(desktop_page)
        scout_data.cookies_modal_handled = cookie_handled
        if cookie_handled:
            desktop_page.wait_for_timeout(1000)

        # Get page info
        scout_data.page_title = desktop_page.title()
        scout_data.page_url = desktop_page.url

        # Desktop screenshot
        desktop_screenshot_path = SCREENSHOT_DIR / f"{session_id}_desktop.png"
        desktop_page.screenshot(
            path=str(desktop_screenshot_path),
            full_page=True
        )
        scout_data.desktop_screenshot_path = str(desktop_screenshot_path)

        with open(desktop_screenshot_path, "rb") as f:
            scout_data.desktop_screenshot_base64 = base64.b64encode(f.read()).decode("utf-8")

        # Extract DOM
        scout_data.dom_snapshot = desktop_page.content()

        # Extract element info
        elem_info = _extract_element_info_sync(desktop_page)
        scout_data.images_found = elem_info["images_found"]
        scout_data.forms_found = elem_info["forms_found"]
        scout_data.links_found = elem_info["links_found"]
        scout_data.buttons_found = elem_info["buttons_found"]
        scout_data.videos_found = elem_info["videos_found"]

        for el in elem_info["elements"]:
            scout_data.element_coordinates.append(ElementCoordinate(**el))

        desktop_ctx.close()

        # ── MOBILE SCAN (375x812) ──────────────────────────────────
        try:
            mobile_ctx = browser.new_context(
                viewport={"width": 375, "height": 812},
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
                is_mobile=True
            )
            mobile_page = mobile_ctx.new_page()
            mobile_page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
            mobile_page.wait_for_timeout(2000)

            _try_dismiss_cookie_modal_sync(mobile_page)

            mobile_screenshot_path = SCREENSHOT_DIR / f"{session_id}_mobile.png"
            mobile_page.screenshot(
                path=str(mobile_screenshot_path),
                full_page=True
            )
            scout_data.mobile_screenshot_path = str(mobile_screenshot_path)

            with open(mobile_screenshot_path, "rb") as f:
                scout_data.mobile_screenshot_base64 = base64.b64encode(f.read()).decode("utf-8")

            mobile_ctx.close()
        except Exception as e:
            logger.warning(f"Mobile scan failed: {e}")
            scout_data.errors.append(f"Mobile scan failed: {str(e)}")

        browser.close()

    scout_data.load_time_ms = round((time.time() - start_time) * 1000, 2)
    return scout_data


async def run_scout(state: ScanState) -> ScanState:
    """
    Agent A: The Scout
    - Launches Playwright browser (sync API in thread pool)
    - Visits URL in Desktop (1920x1080) and Mobile (375x812) viewports
    - Dismisses cookie modals
    - Takes full-page screenshots
    - Dumps DOM snapshot
    - Extracts element coordinates
    """
    state.scan_status = ScanStatus.SCOUTING
    state.progress_pct = 5
    state.progress_message = "🔍 Scout: Connecting to target site..."
    logger.info(f"Scout starting scan of {state.target_url}")

    try:
        # Run sync Playwright in a thread to avoid event loop conflicts
        loop = asyncio.get_event_loop()
        scout_data = await loop.run_in_executor(
            _executor,
            _run_scout_sync,
            state.target_url,
            state.session_id,
        )

        if scout_data.errors and not scout_data.dom_snapshot:
            state.scout_data = scout_data
            state.error = f"Scout: Unable to access {state.target_url} - {scout_data.errors[0]}"
            state.scan_status = ScanStatus.FAILED
            return state

        state.scout_data = scout_data
        state.progress_pct = 30
        state.progress_message = "✅ Scout: Site reconnaissance complete!"
        logger.info(f"Scout complete: {scout_data.images_found} images, {scout_data.forms_found} forms, {scout_data.links_found} links")

    except Exception as e:
        logger.error(f"Scout failed: {e}", exc_info=True)
        state.scout_data = ScoutData(errors=[str(e)])
        state.error = f"Scout Agent failed: {str(e)}"
        state.scan_status = ScanStatus.FAILED

    return state
