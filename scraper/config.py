"""Project-wide paths and constants."""
from pathlib import Path

# Repo root = parent of the `scraper` package directory.
ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"
ARTISTS_DIR = DATA_DIR / "artists"          # one JSON file per artist (lyrics payload)
INDEX_PATH = DATA_DIR / "artists_index.json"  # master list + crawl state
PROFILE_DIR = ROOT / ".browser_profile"      # patchright persistent profile (cleared CF session)

# Source editorial page that lists all Moroccan rappers.
LIST_URL = "https://genius.com/Genius-morocco-moroccan-rappers-lyrics"

# Polite crawling defaults.
REQUEST_DELAY_SEC = 1.5   # base delay between page loads
NAV_TIMEOUT_MS = 60_000

for _d in (DATA_DIR, ARTISTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
