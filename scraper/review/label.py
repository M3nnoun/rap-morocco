"""Interactive keyboard labeler for auditing matched artists.

Goes through every Stage 2 matched artist one at a time (largest catalogs first,
so famous wrong namesakes like Scarface/Viper show up early) and lets you decide
its fate with single keypresses. Decisions are saved after every key, so you can
quit and resume anytime.

Keys:
    K       keep this artist
    Enter   skip  -> marks it for removal
    Space   go back to the previous artist
    Q       save and quit

As you review, a browser window opens each artist's Genius page automatically so
you can verify it visually. Use --no-browser to skip that.

Run the review (in your own terminal, not through an automation tool):
    python -m scraper.review.label
    python -m scraper.review.label --no-browser

See a summary of decisions so far:
    python -m scraper.review.label --summary

Apply the decisions (deletes the artists you marked for removal):
    python -m scraper.review.label --apply
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .. import config

DECISIONS_PATH = config.DATA_DIR / "review_decisions.json"


# ----------------------------- data loading --------------------------------

def load_matched() -> list[dict]:
    """Matched artists (status 'done'), largest catalogs first."""
    index = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))
    done = [a for a in index["artists"] if a.get("status") == "done"]
    return sorted(done, key=lambda a: -(a.get("song_count") or 0))


def sample_titles(slug: str, n: int = 12) -> list[str]:
    f = config.ARTISTS_DIR / f"{slug}.json"
    if not f.exists():
        return []
    data = json.loads(f.read_text(encoding="utf-8"))
    return [s.get("title") or "" for s in data.get("songs", [])[:n]]


def load_decisions() -> dict:
    if DECISIONS_PATH.exists():
        return json.loads(DECISIONS_PATH.read_text(encoding="utf-8"))
    return {}


def save_decisions(d: dict) -> None:
    DECISIONS_PATH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


# ----------------------------- key input -----------------------------------

def read_key() -> str:
    """Return a normalized key name: 'keep', 'remove', 'back', 'quit', or ''."""
    try:
        import msvcrt  # Windows
        ch = msvcrt.getch()
    except ImportError:  # POSIX fallback
        import termios, tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1).encode()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch in (b"k", b"K"):
        return "keep"
    if ch in (b"\r", b"\n"):
        return "remove"
    if ch == b" ":
        return "back"
    if ch in (b"s", b"S"):
        return "stop"
    if ch in (b"q", b"Q", b"\x03"):  # q or Ctrl-C
        return "quit"
    return ""


# ----------------------------- rendering -----------------------------------

def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def render(artist: dict, pos: int, total: int, decisions: dict) -> None:
    clear()
    kept = sum(1 for v in decisions.values() if v == "keep")
    removed = sum(1 for v in decisions.values() if v == "remove")
    cur = decisions.get(artist["slug"])
    cur_label = {"keep": "KEEP", "remove": "REMOVE"}.get(cur, "— undecided —")

    bar = "=" * 64
    print(bar)
    print(f"  Artist {pos + 1} / {total}      kept: {kept}   to-remove: {removed}")
    print(bar)
    print()
    print(f"  NAME      {artist['name']}")
    print(f"  SONGS     {artist.get('song_count')}")
    print(f"  URL       {artist.get('artist_url')}")
    print(f"  CURRENT   {cur_label}")
    print()
    print("  Sample titles:")
    for t in sample_titles(artist["slug"]):
        print(f"     - {t}")
    print()
    print(bar)
    print("  [K] keep   [Enter] skip->remove   [Space] back   [S] stop load   [Q] quit")
    print(bar)


# ----------------------------- commands ------------------------------------

def cmd_summary() -> None:
    decisions = load_decisions()
    matched = load_matched()
    kept = [a for a in matched if decisions.get(a["slug"]) == "keep"]
    removed = [a for a in matched if decisions.get(a["slug"]) == "remove"]
    undecided = [a for a in matched if a["slug"] not in decisions]
    print(f"matched artists: {len(matched)}")
    print(f"  keep:      {len(kept)}")
    print(f"  remove:    {len(removed)}")
    print(f"  undecided: {len(undecided)}  (kept by default unless you skip them)")
    if removed:
        print("\nmarked for removal:")
        for a in removed:
            print(f"  - {a['name']}  ({a.get('song_count')} songs)")


def cmd_apply() -> None:
    decisions = load_decisions()
    remove_slugs = {s for s, v in decisions.items() if v == "remove"}
    if not remove_slugs:
        print("No artists marked for removal.")
        return
    index = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))
    n = 0
    for a in index["artists"]:
        if a["slug"] in remove_slugs:
            a["status"] = "dropped"
            a["song_count"] = 0
            f = config.ARTISTS_DIR / f"{a['slug']}.json"
            if f.exists():
                f.unlink()
            n += 1
    config.INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Removed {n} artists. Index updated.")


def cmd_review(use_browser: bool = True) -> None:
    artists = load_matched()
    if not artists:
        print("No matched artists to review.")
        return
    decisions = load_decisions()
    # Start at the first undecided artist.
    pos = next((i for i, a in enumerate(artists) if a["slug"] not in decisions), 0)

    gb = None
    if use_browser:
        from ..browser import GeniusBrowser
        print("Opening browser (clearing Cloudflare)...")
        gb = GeniusBrowser().__enter__()

    last_shown = None
    try:
        while 0 <= pos < len(artists):
            artist = artists[pos]
            if gb is not None and artist.get("artist_url") and artist["artist_url"] != last_shown:
                gb.show(artist["artist_url"])
                last_shown = artist["artist_url"]
            render(artist, pos, len(artists), decisions)
            key = read_key()
            if key == "keep":
                decisions[artist["slug"]] = "keep"
                save_decisions(decisions)
                pos += 1
            elif key == "remove":
                decisions[artist["slug"]] = "remove"
                save_decisions(decisions)
                pos += 1
            elif key == "back":
                pos = max(0, pos - 1)
            elif key == "stop":
                if gb is not None:
                    gb.stop_loading()  # halt current page load; stay on this artist
            elif key == "quit":
                save_decisions(decisions)
                break
    finally:
        if gb is not None:
            gb.__exit__(None, None, None)

    clear()
    cmd_summary()
    print("\nDone reviewing. To delete the marked artists, run:")
    print("    python -m scraper.review.label --apply")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", action="store_true", help="show decisions so far")
    ap.add_argument("--apply", action="store_true", help="delete artists marked for removal")
    ap.add_argument("--no-browser", action="store_true", help="don't open artist pages")
    args = ap.parse_args()
    if args.summary:
        cmd_summary()
    elif args.apply:
        cmd_apply()
    else:
        cmd_review(use_browser=not args.no_browser)


if __name__ == "__main__":
    main()
