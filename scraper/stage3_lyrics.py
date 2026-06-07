"""Stage 3 - scrape lyrics for every discovered song.

Walks each data/artists/<slug>.json produced by Stage 2 and, for every song not
yet scraped, fetches the song page and extracts the raw lyrics from Genius's
`<div data-lyrics-container="true">` blocks.

Lyrics are stored RAW (section tags like [Verse]/[Chorus] preserved, no
normalization) so the later NLP phase can decide how to clean them. Each artist
file is saved after every song, so the crawl is fully resumable.

Run:
    python -m scraper.stage3_lyrics
    python -m scraper.stage3_lyrics --slug 7liwa     # one artist
    python -m scraper.stage3_lyrics --limit-artists 5
"""
from __future__ import annotations

import argparse
import json

from bs4 import BeautifulSoup

from . import config
from .browser import GeniusBrowser


def extract_lyrics(html: str) -> str:
    """Return raw lyrics text from a Genius song page, or '' if none found."""
    soup = BeautifulSoup(html, "html.parser")
    containers = soup.select('[data-lyrics-container="true"]')
    if not containers:
        return ""
    parts = []
    for c in containers:
        for br in c.find_all("br"):
            br.replace_with("\n")
        parts.append(c.get_text())
    return "\n".join(parts).strip()


def _artist_files() -> list:
    return sorted(config.ARTISTS_DIR.glob("*.json"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", help="scrape a single artist by slug")
    ap.add_argument("--limit-artists", type=int, default=0)
    args = ap.parse_args()

    files = _artist_files()
    if args.slug:
        files = [f for f in files if f.stem == args.slug]
    if args.limit_artists:
        files = files[: args.limit_artists]

    total_done = total_fail = 0
    with GeniusBrowser() as gb:
        for fi, path in enumerate(files, 1):
            data = json.loads(path.read_text(encoding="utf-8"))
            songs = data.get("songs", [])
            pending = [s for s in songs if not s.get("lyrics_scraped")]
            if not pending:
                continue
            print(f"[{fi}/{len(files)}] {data['name']}: {len(pending)} songs to scrape")
            for s in pending:
                url = s.get("url")
                try:
                    html = gb.get_html(url)
                    lyrics = extract_lyrics(html)
                    s["lyrics"] = lyrics
                    s["lyrics_found"] = bool(lyrics)
                    s["lyrics_scraped"] = True
                    total_done += 1
                except Exception as e:
                    s["lyrics_scraped"] = False
                    total_fail += 1
                    print(f"    ERROR {s.get('title')}: {e}")
                finally:
                    path.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
    print(f"Done. scraped={total_done} failed={total_fail}")


if __name__ == "__main__":
    main()
