"""Open a visible, Cloudflare-cleared browser so you can browse Genius by hand.

Opens the Moroccan rappers list page by default; pass --url to open something
else (e.g. an artist page). The window stays open until you close it or stop the
process. You can freely click around inside it like a normal browser.

    python -m scraper.open_browser
    python -m scraper.open_browser --url https://genius.com/artists/7liwa
"""
from __future__ import annotations

import argparse
import time

from patchright.sync_api import sync_playwright

from . import config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=config.LIST_URL)
    ap.add_argument("--minutes", type=int, default=60, help="how long to keep it open")
    args = ap.parse_args()

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(config.PROFILE_DIR), headless=False, no_viewport=True
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(args.url, wait_until="domcontentloaded", timeout=config.NAV_TIMEOUT_MS)
        print(f"Opened {args.url} — window will stay open ~{args.minutes} min.")
        print("Close the window or stop this process when done.")
        deadline = time.time() + args.minutes * 60
        try:
            while time.time() < deadline and ctx.pages:
                time.sleep(2)
        except KeyboardInterrupt:
            pass
        finally:
            ctx.close()


if __name__ == "__main__":
    main()
