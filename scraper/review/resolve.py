"""Interactive resolver for the `review` pile (artists with no confident match).

For each review artist it opens a candidate's Genius page in the browser. You
accept the correct candidate (its songs are fetched immediately and the artist
becomes `done`), mark it not-on-Genius, or skip. Resumable: resolved artists
leave the pile.

Keys:
    K        accept the candidate currently shown (fetch its songs)
    1..5     accept candidate by number
    C        cycle to the next candidate (view its page)
    Enter    not on Genius  -> mark not_found
    L        leave for later (skip, stays in review)
    Space    go back to the previous artist
    S        stop page loading
    Q        save and quit

Run it in your own terminal:
    python -m scraper.review.resolve
    python -m scraper.review.resolve --no-browser
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .. import config
from ..stage2_songs import fetch_songs, write_artist_file


def load_index() -> dict:
    return json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))


def save_index(idx: dict) -> None:
    config.INDEX_PATH.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


def read_key() -> str:
    try:
        import msvcrt
        ch = msvcrt.getch()
        if ch in (b"\x00", b"\xe0"):  # special-key prefix (arrows, F-keys)
            msvcrt.getch()
            return ""
    except ImportError:
        import termios, tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1).encode()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch in (b"k", b"K"):
        return "accept"
    if ch in (b"c", b"C"):
        return "cycle"
    if ch in (b"l", b"L"):
        return "skip"
    if ch in (b"s", b"S"):
        return "stop"
    if ch == b" ":
        return "back"
    if ch in (b"\r", b"\n"):
        return "notfound"
    if ch in (b"q", b"Q", b"\x03"):
        return "quit"
    if ch.isdigit() and ch != b"0":
        return f"pick:{int(ch) - 1}"
    return ""


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def render(artist: dict, cur: int, pos: int, total: int, done_n: int, nf_n: int) -> None:
    clear()
    cands = artist.get("candidates") or []
    bar = "=" * 66
    print(bar)
    print(f"  Review {pos + 1} / {total}      resolved: {done_n}    not_found: {nf_n}")
    print(bar)
    print()
    print(f"  LIST NAME   {artist['name']}")
    print()
    if cands:
        print("  Candidates (Genius search results):")
        for i, c in enumerate(cands):
            mark = ">>" if i == cur else "  "
            print(f"   {mark} [{i + 1}] {c.get('name')}")
            print(f"          {c.get('url')}")
        print()
        print(f"  Now viewing candidate [{cur + 1}] in the browser.")
    else:
        print("  (no candidates were found for this name)")
    print()
    print(bar)
    print("  [K]/[1-5] accept shown   [C] next candidate   [Enter] not on Genius")
    print("  [L] skip   [Space] back   [S] stop load   [Q] quit")
    print(bar)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    index = load_index()
    pile = [a for a in index["artists"] if a.get("status") == "review"]
    if not pile:
        print("Review pile is empty. Nothing to resolve.")
        return

    gb = None
    if not args.no_browser:
        from ..browser import GeniusBrowser
        print("Opening browser (clearing Cloudflare)...")
        gb = GeniusBrowser().__enter__()

    cur_cand: dict[str, int] = {}
    shown_url = None
    pos = 0
    done_n = nf_n = 0

    def count(status):
        return sum(1 for a in index["artists"] if a.get("status") == status)

    try:
        while 0 <= pos < len(pile):
            artist = pile[pos]
            if artist.get("status") != "review":  # already handled this session
                pos += 1
                continue
            cands = artist.get("candidates") or []
            cur = cur_cand.setdefault(artist["slug"], 0)
            cur = max(0, min(cur, len(cands) - 1)) if cands else 0

            if gb is not None and cands:
                url = cands[cur].get("url")
                if url and url != shown_url:
                    gb.show(url)
                    shown_url = url

            render(artist, cur, pos, len(pile), count("done"), count("not_found"))
            key = read_key()

            if key == "cycle" and cands:
                cur_cand[artist["slug"]] = (cur + 1) % len(cands)
                shown_url = None  # force re-show
            elif key.startswith("pick:") and cands:
                idx = int(key.split(":")[1])
                if 0 <= idx < len(cands):
                    cur_cand[artist["slug"]] = idx
                    _accept(gb, index, artist, idx)
                    save_index(index)
                    shown_url = None
                    pos += 1
            elif key == "accept" and cands:
                _accept(gb, index, artist, cur)
                save_index(index)
                shown_url = None
                pos += 1
            elif key == "notfound":
                artist["status"] = "not_found"
                artist["song_count"] = 0
                save_index(index)
                pos += 1
            elif key == "skip":
                pos += 1  # stays 'review'
            elif key == "back":
                pos = max(0, pos - 1)
                shown_url = None
            elif key == "stop" and gb is not None:
                gb.stop_loading()
            elif key == "quit":
                save_index(index)
                break
    finally:
        if gb is not None:
            gb.__exit__(None, None, None)

    clear()
    print(f"Done. resolved(done): {count('done')}   not_found: {count('not_found')}   "
          f"still review: {count('review')}")


def _accept(gb, index, artist, cand_idx) -> None:
    """Accept candidate cand_idx for an artist: fetch songs, write file, mark done."""
    cand = artist["candidates"][cand_idx]
    artist["artist_id"] = cand["id"]
    artist["artist_url"] = cand["url"]
    artist["match_confidence"] = "manual"
    if gb is None:
        artist["status"] = "done"
        artist["song_count"] = None
        return
    songs = fetch_songs(gb, cand["id"])
    write_artist_file(artist, songs)
    artist["status"] = "done"
    artist["song_count"] = len(songs)


if __name__ == "__main__":
    main()
