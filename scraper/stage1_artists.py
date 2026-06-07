"""Stage 1 - discover the full list of Moroccan rappers.

Parses the Genius editorial page (an alphabetically ordered list where every
rapper appears on a `- Name` line) and writes data/artists_index.json, the
master list + crawl-state file that later stages consume.

Run:
    python -m scraper.stage1_artists            # fetch live via patchright
    python -m scraper.stage1_artists --cache    # parse a saved _page.html instead
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import unicodedata

from bs4 import BeautifulSoup

from . import config


def slugify(name: str) -> str:
    """Filesystem-safe slug. Falls back to a transliteration-free ascii form."""
    norm = unicodedata.normalize("NFKD", name)
    ascii_only = norm.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_only).strip("-").lower()
    return slug or re.sub(r"\s+", "-", name.strip()).lower()


def parse_artists(html: str) -> list[dict]:
    """Extract artist entries from the editorial page HTML."""
    soup = BeautifulSoup(html, "html.parser")
    containers = soup.select('[data-lyrics-container="true"]')

    # Map any referent link text -> href (a hint; not the artist's own page).
    ref_links: dict[str, str] = {}
    for c in containers:
        for a in c.find_all("a"):
            txt = a.get_text(strip=True)
            href = a.get("href", "")
            if txt and href:
                ref_links.setdefault(txt, href)

    # Flatten container text, converting <br> to newlines first.
    parts = []
    for c in containers:
        for br in c.find_all("br"):
            br.replace_with("\n")
        parts.append(c.get_text())
    text = "\n".join(parts)

    artists: list[dict] = []
    seen: set[str] = set()
    for raw in text.split("\n"):
        line = raw.strip()
        # Artist lines look like "- Name". Section headers ("A", "B", "#") and
        # the intro paragraph never start with a dash.
        m = re.match(r"^[-–—]\s+(.+)$", line)
        if not m:
            continue
        name = m.group(1).strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        artists.append(
            {
                "name": name,
                "slug": slugify(name),
                "list_ref_url": ref_links.get(name),  # may be None
                "artist_id": None,        # resolved in stage 2
                "artist_url": None,       # resolved in stage 2
                "match_confidence": None, # exact | review | not_found
                "status": "pending",      # pending | done | review | not_found
                "song_count": None,
                "candidates": None,       # set when status == "review"
            }
        )
    return artists


def _load_html(use_cache: bool) -> str:
    cache = config.ROOT / "_page.html"
    if use_cache:
        return cache.read_text(encoding="utf-8")
    from .browser import GeniusBrowser

    with GeniusBrowser() as gb:
        html = gb.get_html(config.LIST_URL)
    cache.write_text(html, encoding="utf-8")  # keep a copy for reproducibility
    return html


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", action="store_true", help="parse saved _page.html")
    args = ap.parse_args()

    html = _load_html(args.cache)
    artists = parse_artists(html)

    # De-duplicate slugs (distinct names can collapse to the same slug).
    counts: dict[str, int] = {}
    for a in artists:
        base = a["slug"]
        n = counts.get(base, 0)
        counts[base] = n + 1
        if n:
            a["slug"] = f"{base}-{n+1}"

    index = {
        "source_url": config.LIST_URL,
        "scraped_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "count": len(artists),
        "artists": artists,
    }
    config.INDEX_PATH.write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Discovered {len(artists)} artists -> {config.INDEX_PATH}")
    print("First 10:", ", ".join(a["name"] for a in artists[:10]))


if __name__ == "__main__":
    main()
