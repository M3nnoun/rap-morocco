"""Stage 2 - resolve each artist to a Genius ID and collect their song list.

For every artist in data/artists_index.json this:
  1. resolves the artist's Genius numeric id + page url via /api/search/multi
  2. pages through /api/artists/{id}/songs to gather every song stub
  3. writes a per-artist file data/artists/<slug>.json (the payload that
     Stage 3 later fills with lyrics)

The index is saved after each artist, so the crawl is fully resumable: re-running
skips artists already marked songs_discovered.

Run:
    python -m scraper.stage2_songs
    python -m scraper.stage2_songs --limit 5    # process only first N pending
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import unicodedata
import urllib.parse

from . import config
from .browser import GeniusBrowser

PER_PAGE = 50
MAX_PAGES = 200  # safety cap (~10k songs/artist)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def load_index() -> dict:
    return json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))


def save_index(index: dict) -> None:
    config.INDEX_PATH.write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def resolve_artist(gb: GeniusBrowser, name: str) -> dict:
    """Resolve a stage name to a Genius artist.

    Returns a dict with `status`:
      - "exact": confident match (normalized names equal) -> artist_id/url set
      - "review": no exact match; `candidates` holds the top hits for a human
      - "not_found": the search returned no artists
    Only "exact" matches are auto-ingested, to keep the dataset clean.
    """
    q = urllib.parse.quote(name)
    data = gb.get_json(f"https://genius.com/api/search/multi?q={q}")
    hits = []
    for sec in data.get("response", {}).get("sections", []):
        if sec.get("type") == "artist":
            hits = sec.get("hits", [])
            break
    if not hits:
        return {"status": "not_found", "artist_id": None, "artist_url": None}

    target = _norm(name)
    for h in hits:  # exact normalized-name match wins
        r = h["result"]
        if _norm(r.get("name", "")) == target:
            return {"status": "exact", "artist_id": r["id"], "artist_url": r.get("url")}

    candidates = [
        {"id": h["result"]["id"], "name": h["result"].get("name"), "url": h["result"].get("url")}
        for h in hits[:5]
    ]
    return {"status": "review", "artist_id": None, "artist_url": None, "candidates": candidates}


def fetch_songs(gb: GeniusBrowser, artist_id: int) -> list[dict]:
    """Page through all songs for an artist id, returning normalized stubs."""
    songs: list[dict] = []
    page = 1
    while page <= MAX_PAGES:
        url = (
            f"https://genius.com/api/artists/{artist_id}/songs"
            f"?per_page={PER_PAGE}&page={page}&sort=release_date"
        )
        data = gb.get_json(url).get("response", {})
        batch = data.get("songs", [])
        for s in batch:
            pa = s.get("primary_artist", {}) or {}
            songs.append(
                {
                    "song_id": s.get("id"),
                    "title": s.get("title"),
                    "full_title": s.get("full_title"),
                    "url": s.get("url"),
                    "release_date": s.get("release_date_for_display"),
                    "primary_artist_id": pa.get("id"),
                    "primary_artist_name": pa.get("name"),
                    "is_primary": pa.get("id") == artist_id,
                    "lyrics": None,
                    "lyrics_scraped": False,
                }
            )
        nxt = data.get("next_page")
        if not nxt:
            break
        page = nxt
    return songs


def write_artist_file(artist: dict, songs: list[dict]) -> None:
    payload = {
        "name": artist["name"],
        "slug": artist["slug"],
        "artist_id": artist["artist_id"],
        "artist_url": artist["artist_url"],
        "song_count": len(songs),
        "discovered_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "songs": songs,
    }
    path = config.ARTISTS_DIR / f"{artist['slug']}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="process only N pending artists")
    args = ap.parse_args()

    index = load_index()
    pending = [a for a in index["artists"] if a.get("status") == "pending"]
    if args.limit:
        pending = pending[: args.limit]
    print(f"{len(pending)} pending artists to process (of {index['count']}).")

    with GeniusBrowser() as gb:
        for i, artist in enumerate(pending, 1):
            name = artist["name"]
            try:
                if not artist.get("artist_id"):
                    res = resolve_artist(gb, name)
                    artist["match_confidence"] = res["status"]
                    if res["status"] == "exact":
                        artist["artist_id"] = res["artist_id"]
                        artist["artist_url"] = res["artist_url"]
                    elif res["status"] == "review":
                        artist["status"] = "review"
                        artist["candidates"] = res["candidates"]
                        print(f"[{i}/{len(pending)}] {name}: REVIEW ({len(res['candidates'])} candidates)")
                        save_index(index)
                        continue
                    else:  # not_found
                        artist["status"] = "not_found"
                        artist["song_count"] = 0
                        print(f"[{i}/{len(pending)}] {name}: NOT FOUND")
                        save_index(index)
                        continue
                songs = fetch_songs(gb, artist["artist_id"])
                write_artist_file(artist, songs)
                artist["status"] = "done"
                artist["song_count"] = len(songs)
                print(f"[{i}/{len(pending)}] {name} (id={artist['artist_id']}): {len(songs)} songs")
            except Exception as e:  # keep crawl alive; leave artist pending
                print(f"[{i}/{len(pending)}] {name}: ERROR {e}")
            finally:
                save_index(index)

    from collections import Counter
    by_status = Counter(a.get("status") for a in index["artists"])
    print("Status:", dict(by_status))


if __name__ == "__main__":
    main()
