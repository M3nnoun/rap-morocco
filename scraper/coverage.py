"""Coverage report: original list (Stage 1) vs what we resolved (links/songs).

Compares every name discovered on the Genius editorial page against its current
status, so you can see what has a real artist link and what still doesn't.

    python -m scraper.coverage                 # summary to screen
    python -m scraper.coverage --csv data/coverage_report.csv
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter

from . import config

STATUS_MEANING = {
    "done": "has link + songs",
    "review": "no link yet (ambiguous; candidates saved)",
    "not_found": "no Genius result at all",
    "dropped": "removed in review (wrong/duplicate)",
    "pending": "not processed",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="write the full per-artist comparison to CSV")
    args = ap.parse_args()

    index = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))
    artists = index["artists"]
    counts = Counter(a.get("status") for a in artists)
    total = len(artists)

    print(f"Original list: {total} names\n")
    for status in ("done", "review", "not_found", "dropped", "pending"):
        n = counts.get(status, 0)
        if n:
            print(f"  {status:10} {n:4}  ({n*100//total}%)  - {STATUS_MEANING[status]}")
    have_link = counts.get("done", 0)
    no_link = total - have_link
    print(f"\n  WITH a usable link/songs: {have_link}")
    print(f"  WITHOUT a link:           {no_link}  (mostly the 'review' pile to recover)")

    if args.csv:
        rows = []
        for a in artists:
            cand = (a.get("candidates") or [{}])[0] if a.get("candidates") else {}
            rows.append(
                {
                    "name": a["name"],
                    "slug": a["slug"],
                    "status": a.get("status"),
                    "song_count": a.get("song_count"),
                    "artist_url": a.get("artist_url") or "",
                    "top_candidate_name": cand.get("name", ""),
                    "top_candidate_url": cand.get("url", ""),
                }
            )
        rows.sort(key=lambda r: (r["status"] or "", r["name"].lower()))
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"\nWrote {len(rows)} rows -> {args.csv}")


if __name__ == "__main__":
    main()
