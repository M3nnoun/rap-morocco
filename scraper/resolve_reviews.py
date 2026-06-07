"""Helper to resolve artists flagged `review` in Stage 2.

A "review" artist had no exact name match; Stage 2 saved the top search
candidates instead of guessing. Use this tool to inspect them and either pick
the correct candidate (re-queues the artist for Stage 2 song discovery) or drop
it as not-on-Genius.

List all pending reviews:
    python -m scraper.resolve_reviews

Pick candidate #0 for an artist (then re-run stage2 to fetch its songs):
    python -m scraper.resolve_reviews --slug 2said --pick 0

Set an explicit Genius id/url manually:
    python -m scraper.resolve_reviews --slug 2said --id 123 --url https://genius.com/artists/...

Drop as not found:
    python -m scraper.resolve_reviews --slug 2said --drop
"""
from __future__ import annotations

import argparse
import json

from . import config


def _load():
    return json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))


def _save(idx):
    config.INDEX_PATH.write_text(
        json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _find(idx, slug):
    for a in idx["artists"]:
        if a["slug"] == slug:
            return a
    raise SystemExit(f"No artist with slug '{slug}'")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug")
    ap.add_argument("--pick", type=int, help="index into the candidates list")
    ap.add_argument("--id", type=int, help="set Genius artist id manually")
    ap.add_argument("--url", help="set Genius artist url manually")
    ap.add_argument("--drop", action="store_true", help="mark as not_found")
    args = ap.parse_args()

    idx = _load()

    if not args.slug:  # list mode
        reviews = [a for a in idx["artists"] if a.get("status") == "review"]
        print(f"{len(reviews)} artists need review:\n")
        for a in reviews:
            print(f"- {a['name']}  (slug={a['slug']})")
            for i, c in enumerate(a.get("candidates") or []):
                print(f"    [{i}] {c['name']}  id={c['id']}  {c['url']}")
        return

    artist = _find(idx, args.slug)

    if args.drop:
        artist["status"] = "not_found"
        artist["song_count"] = 0
    elif args.pick is not None:
        cand = (artist.get("candidates") or [])[args.pick]
        artist["artist_id"] = cand["id"]
        artist["artist_url"] = cand["url"]
        artist["match_confidence"] = "manual"
        artist["status"] = "pending"  # Stage 2 will now fetch its songs
    elif args.id:
        artist["artist_id"] = args.id
        artist["artist_url"] = args.url
        artist["match_confidence"] = "manual"
        artist["status"] = "pending"
    else:
        raise SystemExit("Provide --pick, --id, or --drop")

    _save(idx)
    print(f"Updated {artist['name']}: status={artist['status']} id={artist['artist_id']}")


if __name__ == "__main__":
    main()
