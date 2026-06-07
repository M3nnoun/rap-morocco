"""Cloudflare-clearing browser session built on patchright.

genius.com sits behind a Cloudflare interactive challenge that blocks plain
HTTP clients (requests/httpx return 403) and even vanilla Playwright. patchright
(a stealth Playwright fork) clears it automatically using a persistent profile.

Usage:
    with GeniusBrowser() as gb:
        html = gb.get_html("https://genius.com/...")
        data = gb.get_json("https://genius.com/api/...")
"""
from __future__ import annotations

import time

from patchright.sync_api import sync_playwright

from . import config


class GeniusBrowser:
    """A persistent, Cloudflare-cleared browser context for genius.com."""

    def __init__(self, headless: bool = False):
        # Cloudflare's interactive Turnstile is far more likely to clear with a
        # headed browser; headless is offered but not recommended.
        self.headless = headless
        self._pw = None
        self._ctx = None
        self._page = None

    def __enter__(self) -> "GeniusBrowser":
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch_persistent_context(
            str(config.PROFILE_DIR),
            headless=self.headless,
            no_viewport=True,
        )
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        return self

    def __exit__(self, *exc) -> None:
        try:
            if self._ctx:
                self._ctx.close()
        finally:
            if self._pw:
                self._pw.stop()

    def _wait_past_cloudflare(self, max_seconds: int = 40) -> bool:
        """Poll until the Cloudflare 'Just a moment...' interstitial clears."""
        for _ in range(max_seconds):
            self._page.wait_for_timeout(1000)
            try:
                title = self._page.title()
            except Exception:
                title = ""
            if title and "moment" not in title.lower() and "scrrr" not in title.lower():
                self._page.wait_for_timeout(1500)  # let real content settle
                return True
        return False

    def _rewarm(self) -> bool:
        """Re-clear Cloudflare by navigating to a normal page (refreshes cf_clearance)."""
        try:
            self._page.goto(
                "https://genius.com/", wait_until="domcontentloaded",
                timeout=config.NAV_TIMEOUT_MS,
            )
        except Exception:
            return False
        return self._wait_past_cloudflare()

    def show(self, url: str) -> None:
        """Kick off navigation for human viewing WITHOUT blocking.

        Uses wait_until="commit" so it returns the moment navigation starts (not
        when the page finishes loading); the window keeps rendering while you
        decide. The session is already Cloudflare-cleared, so artist pages load
        without re-challenging.
        """
        try:
            self._page.goto(url, wait_until="commit", timeout=10_000)
        except Exception:
            pass  # viewing is non-critical; ignore navigation hiccups/timeouts

    def stop_loading(self) -> None:
        """Stop the current page from loading further (like the browser's X button)."""
        try:
            self._page.evaluate("window.stop()")
        except Exception:
            pass

    def get_html(self, url: str) -> str:
        """Navigate to a page and return its fully rendered HTML."""
        self._page.goto(url, wait_until="domcontentloaded", timeout=config.NAV_TIMEOUT_MS)
        if not self._wait_past_cloudflare():
            raise RuntimeError(f"Cloudflare challenge not cleared for {url}")
        time.sleep(config.REQUEST_DELAY_SEC)
        for _ in range(5):
            try:
                return self._page.content()
            except Exception:
                self._page.wait_for_timeout(1500)
        return self._page.content()

    def get_json(self, url: str, _retries: int = 3) -> dict:
        """Fetch a genius.com JSON API endpoint from within the cleared context.

        Reuses the page's request context so the cf_clearance cookie and browser
        TLS fingerprint are applied automatically. If Cloudflare clearance has
        expired (403), it re-warms the session and retries, so long crawls
        self-heal instead of dying.
        """
        for attempt in range(_retries):
            try:
                resp = self._page.request.get(url, timeout=config.NAV_TIMEOUT_MS)
            except Exception:  # transient network error (ECONNRESET, timeout, ...)
                if attempt < _retries - 1:
                    time.sleep(2 + attempt * 2)
                    continue
                raise
            if resp.ok:
                time.sleep(config.REQUEST_DELAY_SEC)
                return resp.json()
            if resp.status in (403, 429) and attempt < _retries - 1:
                # Clearance expired or rate-limited: re-clear and retry.
                self._rewarm()
                time.sleep(2 + attempt * 2)  # small backoff
                continue
            raise RuntimeError(f"API {url} returned {resp.status}")
        raise RuntimeError(f"API {url} failed after {_retries} attempts")
