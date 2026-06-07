"""Apply an audited CSV: remove artists you marked `drop`.

Workflow:
    python -m scraper.audit_matches --csv data/audit.csv   # export
    # ... open data/audit.csv, put "drop" in the decision column for wrong artists ...
    python -m scraper.apply_audit data/audit.csv           # apply

For each row whose `decision` is "drop", this deletes the per-artist JSON file
and marks the artist `dropped` in the index (so it won't be re-fetched). It's
safe to re-run.
"""
from __future__ import annotations

import argparse
import csv
import json

from . import config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_path")
    args = ap.parse_args()

    with open(args.csv_path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    drops = {r["slug"] for r in rows if (r.get("decision") or "").strip().lower() == "drop"}
    if not drops:
        print("No rows marked 'drop'. Nothing to do.")
        return

    index = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))
    removed = 0
    for a in index["artists"]:
        if a["slug"] in drops:
            a["status"] = "dropped"
            a["song_count"] = 0
            f = config.ARTISTS_DIR / f"{a['slug']}.json"
            if f.exists():
                f.unlink()
            removed += 1
    config.INDEX_PATH.write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Dropped {removed} artists (of {len(drops)} marked). Index updated.")


if __name__ == "__main__":
    main()
