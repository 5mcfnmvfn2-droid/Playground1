"""Thin Playwright wrapper.

Owns one browser + one context for the lifetime of a scrape so cookies and
HTTP/2 connections are reused. Pages are spun up per-fetch.
"""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from .config import DEFAULT_NAV_TIMEOUT_MS, DEFAULT_USER_AGENT

log = logging.getLogger(__name__)


class BrowserSession:
    """Lifetime: open() → fetch_html() many times → close().

    Use the `session()` context manager below rather than instantiating
    directly; it guarantees the Playwright runtime is shut down even on error.
    """

    def __init__(
        self,
        *,
        headful: bool = False,
        user_agent: str = DEFAULT_USER_AGENT,
        nav_timeout_ms: int = DEFAULT_NAV_TIMEOUT_MS,
        delay_s: float = 0.0,
    ) -> None:
        self.headful = headful
        self.user_agent = user_agent
        self.nav_timeout_ms = nav_timeout_ms
        self.delay_s = delay_s
        self._pw = None
        self._browser: Browser | None = None
        self._ctx: BrowserContext | None = None
        self._last_request_at = 0.0

    def open(self) -> None:
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=not self.headful)
        self._ctx = self._browser.new_context(
            user_agent=self.user_agent,
            locale="en-GB",
            viewport={"width": 1440, "height": 900},
        )
        self._ctx.set_default_navigation_timeout(self.nav_timeout_ms)

    def close(self) -> None:
        if self._ctx:
            self._ctx.close()
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._ctx = self._browser = self._pw = None

    def _throttle(self) -> None:
        if self.delay_s <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.delay_s:
            time.sleep(self.delay_s - elapsed)
        self._last_request_at = time.monotonic()

    def fetch_html(self, url: str, *, wait_selector: str | None = None) -> str:
        """Navigate to `url`, optionally wait for `wait_selector`, return HTML.

        Always waits for `networkidle` before serialising. Cookie banners are
        dismissed best-effort — KTM uses OneTrust, so we click the accept
        button if it appears within a short timeout.
        """
        if self._ctx is None:
            raise RuntimeError("BrowserSession not opened")
        self._throttle()
        page = self._ctx.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded")
            self._dismiss_cookies(page)
            try:
                page.wait_for_load_state("networkidle", timeout=self.nav_timeout_ms)
            except Exception:
                # networkidle isn't strictly required; some KTM pages keep
                # background requests open (analytics beacons). DOM content is
                # usually enough.
                log.debug("networkidle timeout for %s, continuing", url)
            if wait_selector:
                try:
                    page.wait_for_selector(wait_selector, timeout=5_000)
                except Exception:
                    log.debug("wait_selector %s missed on %s", wait_selector, url)
            self._expand_accordions(page)
            return page.content()
        finally:
            page.close()

    @staticmethod
    def _dismiss_cookies(page: Page) -> None:
        for selector in (
            "#onetrust-accept-btn-handler",
            "button#onetrust-accept-btn-handler",
            "button:has-text('Accept All')",
            "button:has-text('Accept all')",
        ):
            try:
                btn = page.locator(selector).first
                if btn.is_visible(timeout=750):
                    btn.click(timeout=2_000)
                    return
            except Exception:
                continue

    @staticmethod
    def _expand_accordions(page: Page) -> None:
        """KTM model pages tuck specs into collapsed accordions — open them so
        the rendered HTML contains the values we want to scrape."""
        for selector in (
            "button[aria-expanded='false']",
            "details:not([open]) > summary",
        ):
            try:
                handles = page.locator(selector).element_handles()
            except Exception:
                continue
            for h in handles:
                try:
                    h.click(timeout=500)
                except Exception:
                    pass


@contextmanager
def session(**kwargs) -> Iterator[BrowserSession]:
    s = BrowserSession(**kwargs)
    s.open()
    try:
        yield s
    finally:
        s.close()
