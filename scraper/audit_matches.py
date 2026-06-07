"""Audit Stage 2 matches to catch name collisions (wrong same-named artists).

Exact name matching can grab a famous international namesake instead of the
Moroccan rapper (e.g. "Scarface" -> the US rapper). This tool surfaces likely
suspects so a human can verify and drop/repick them. It reads only local files
(no network).

    python -m scraper.audit_matches                 # ranked suspect report
    python -m scraper.audit_matches --all           # list every matched artist
    python -m scraper.audit_matches --csv audit.csv # write a spreadsheet

Mark a wrong match with the review helper:
    python -m scraper.resolve_reviews --slug scarface --drop
"""
from __future__ import annotations

import argparse
import csv
import json
import re

from . import config

# Cheap signal: share of a string that is Latin letters (Darija in Arabic script
# / Arabizi with digits scores lower; plain English titles score ~1.0).
_LATIN = re.compile(r"[A-Za-z]")


def latin_ratio(text: str) -> float:
    chars = [c for c in text if c.isalnum()]
    if not chars:
        return 0.0
    return sum(bool(_LATIN.match(c)) for c in chars) / len(chars)


def suspect_score(artist: dict) -> float:
    """Higher = more likely a wrong (non-Moroccan) namesake."""
    songs = artist.get("songs", [])
    n = len(songs)
    titles = " ".join(s.get("title") or "" for s in songs[:30])
    lat = latin_ratio(titles)
    score = 0.0
    if n > 150:           # very large catalogs are rarely the niche local artist
        score += 1.0
    if n > 300:
        score += 1.0
    if lat > 0.95:        # entirely Latin/English titles, no Arabic/Arabizi mix
        score += 1.0
    # short, common dictionary-word names collide most
    if len(artist.get("name", "")) <= 7 and " " not in artist.get("name", ""):
        score += 0.5
    return score


def load_done() -> list[dict]:
    out = []
    for f in sorted(config.ARTISTS_DIR.glob("*.json")):
        out.append(json.loads(f.read_text(encoding="utf-8")))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="list every artist, not just suspects")
    ap.add_argument("--csv", help="write full report to a CSV file")
    args = ap.parse_args()

    artists = load_done()
    rows = []
    for a in artists:
        songs = a.get("songs", [])
        rows.append(
            {
                "decision": "",  # <-- you fill this: leave blank to keep, write "drop" to remove
                "name": a["name"],
                "slug": a["slug"],
                "songs": len(songs),
                "sample_titles": " | ".join((s.get("title") or "") for s in songs[:10]),
                "url": a.get("artist_url"),
                "suspect": round(suspect_score(a), 2),
            }
        )

    if args.csv:
        # Sort by catalog size so famous namesakes (Scarface, Viper, ...) surface first.
        ordered = sorted(rows, key=lambda r: -r["songs"])
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(ordered[0].keys()))
            w.writeheader()
            w.writerows(ordered)
        print(f"Wrote {len(ordered)} rows -> {args.csv}")
        print("Open it, put 'drop' in the decision column for wrong artists, save,")
        print("then run:  python -m scraper.apply_audit data/audit.csv")
        return

    shown = sorted(rows, key=lambda r: -r["suspect"])
    if not args.all:
        shown = [r for r in shown if r["suspect"] >= 1.5]
    print(f"{len(shown)} {'artists' if args.all else 'SUSPECT artists (score >= 1.5)'}:\n")
    print(f"{'score':>5} {'songs':>5}  {'name':22} sample titles")
    for r in shown:
        print(f"{r['suspect']:>5} {r['songs']:>5}  {r['name'][:22]:22} {r['sample'][:60]}")


if __name__ == "__main__":
    main()
