"""Add (or rescue) a single artist by their Genius artist-page URL.

Useful when Stage 2 missed someone or matched the wrong/duplicate page. It
resolves the numeric artist id from the page, fetches the full song list, writes
the per-artist JSON file, and records the artist in the index as `done`.

    python -m scraper.add_artist --url https://genius.com/artists/Lmoutchou-mobydick
    python -m scraper.add_artist --url <url> --slug lmoutchou-aka-mobydick  # update an existing entry
    python -m scraper.add_artist --url <url> --name "Mobydick"              # override display name
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re

from . import config
from .browser import GeniusBrowser
from .stage1_artists import slugify
from .stage2_songs import fetch_songs, write_artist_file


def resolve_id_and_name(gb: GeniusBrowser, url: str) -> tuple[int, str]:
    """From an artist page, return (artist_id, display_name)."""
    html = gb.get_html(url)
    # The main artist's id dominates the "/artists/<id>" references on their page.
    ids = re.findall(r"/artists/(\d+)", html)
    if not ids:
        raise SystemExit(f"Could not find an artist id on {url}")
    artist_id = int(collections.Counter(ids).most_common(1)[0][0])
    m = re.search(r"<title>(.*?)</title>", html)
    name = ""
    if m:
        name = re.sub(r"\s*Lyrics,?\s*Songs,?.*$", "", m.group(1)).strip()
        name = re.sub(r"\s*\|\s*Genius.*$", "", name).strip()
    return artist_id, name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--slug", help="attach to an existing index entry with this slug")
    ap.add_argument("--name", help="override the display name")
    args = ap.parse_args()

    index = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))

    with GeniusBrowser() as gb:
        artist_id, page_name = resolve_id_and_name(gb, args.url)
        name = args.name or page_name or args.slug or str(artist_id)
        slug = args.slug or slugify(name)
        print(f"Resolved: {name!r}  id={artist_id}  slug={slug}")
        songs = fetch_songs(gb, artist_id)

    artist = {"name": name, "slug": slug, "artist_id": artist_id, "artist_url": args.url}
    write_artist_file(artist, songs)

    # Update an existing index entry (by slug) or append a new one.
    entry = next((a for a in index["artists"] if a["slug"] == slug), None)
    if entry is None:
        entry = {"name": name, "slug": slug, "list_ref_url": None, "candidates": None}
        index["artists"].append(entry)
        index["count"] = len(index["artists"])
    entry.update(
        {
            "name": name,
            "artist_id": artist_id,
            "artist_url": args.url,
            "match_confidence": "manual",
            "status": "done",
            "song_count": len(songs),
            "candidates": None,
        }
    )
    index["scraped_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    config.INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Added {name}: {len(songs)} songs -> data/artists/{slug}.json")


if __name__ == "__main__":
    main()
