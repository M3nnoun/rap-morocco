# 🎤 Moroccan Rap — Dataset & Collaboration Map

A research project mapping the Moroccan rap scene from [Genius](https://genius.com):
a reproducible scraping pipeline that builds a lyrics-ready dataset, plus an
**interactive collaboration map** of who works with whom.

**🌐 Live map:** https://m3nnoun.github.io/rap-morocco/

> This is the **data-collection + network-analysis** phase of a larger NLP project.
> The planned NLP work (topic modeling per artist, similar-artist and
> similar-track discovery) builds on the dataset produced here.

---

## The collaboration map

Every node is a rapper; a link means they appear together on a track (a shared
song on Genius). Node size = number of collaborators, color = detected
community ("scene"). The layout is precomputed and frozen for smooth,
jitter-free exploration.

- **283 rappers · 844 collaborations · 16 scenes**
- Click a rapper to spotlight their collaborators, search by name, toggle labels
  and solo artists.

The map is a single self-contained `index.html` (the vis-network library is
inlined) — it works offline and is what GitHub Pages serves as the site.

Regenerate it from the data with:

```bash
python -m scraper.build_collab_map
```

---

## The dataset

| | |
|---|---|
| Artists | **283** |
| Songs (metadata) | **10,754** (own + features) |
| Source | genius.com |
| Format | one JSON file per artist in `data/artists/` |

Built in three resumable stages. Genius sits behind a Cloudflare interactive
challenge that blocks plain HTTP clients (`requests`/`httpx` get `403`) and even
vanilla Playwright, so the pipeline uses **[patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright)**
(a stealth Playwright fork) with a persistent, headed browser profile to clear it.

| Stage | Module | Output |
|------|--------|--------|
| 1. Discover artists | `scraper.stage1_artists` | `data/artists_index.json` (601 names from the editorial list) |
| 2. Discover songs | `scraper.stage2_songs` | per-artist files with song stubs |
| 3. Scrape lyrics | `scraper.stage3_lyrics` | raw lyrics filled into the per-artist files *(pending)* |

`data/artists_index.json` is the single source of truth for what exists and
what's been done; every stage saves progress incrementally and is resumable.

### Matching & curation

Stage 2 resolves each stage name to a Genius artist via the search API and only
auto-accepts **exact** matches, to avoid ingesting a wrong same-named artist
(e.g. a Moroccan `Scarface` vs the US rapper). Ambiguous names are flagged
`review`; wrong/duplicate matches are removed. The repo includes tooling for this
human-in-the-loop curation:

| Tool | Purpose |
|------|---------|
| `scraper.review.resolve` | interactive keyboard tool to resolve the `review` pile (opens candidate pages) |
| `scraper.review.label` | review matched artists, mark wrong ones for removal |
| `scraper.add_artist --url <genius url>` | manually add/rescue an artist by URL |
| `scraper.coverage` | report: original list vs what's resolved |
| `scraper.audit_matches` | export matched artists to CSV for sanity-checking |

---

## Setup

Requires Python 3.11+ with:

```bash
pip install patchright beautifulsoup4 requests pandas networkx
python -m patchright install chromium
```

## Usage

```bash
python -m scraper.stage1_artists        # discover artists
python -m scraper.stage2_songs          # discover songs (headed browser opens)
python -m scraper.review.resolve        # triage ambiguous matches
python -m scraper.stage3_lyrics         # scrape lyrics
python -m scraper.build_collab_map      # rebuild the interactive map (index.html)
```

A Chrome window opens during stages that hit Genius — leave it open until the
stage finishes. The crawl self-heals on Cloudflare/network errors.

## Data schema

`data/artists/<slug>.json`:

```json
{
  "name": "7liwa",
  "slug": "7liwa",
  "artist_id": 88906,
  "artist_url": "https://genius.com/artists/7liwa",
  "song_count": 109,
  "songs": [
    {
      "song_id": 257832,
      "title": "Batal L3alam",
      "url": "https://genius.com/7liwa-batal-l3alam-lyrics",
      "release_date": "2017",
      "primary_artist_name": "7liwa",
      "is_primary": true,
      "lyrics": null,
      "lyrics_scraped": false
    }
  ]
}
```

`is_primary` distinguishes an artist's own songs from guest features.

## Roadmap

- [ ] **Stage 3** — scrape lyrics for all ~10.7k songs
- [ ] **NLP** — clean/normalize Darija (Arabic script + Arabizi + French/English),
      topic modeling per artist, similar-artist & similar-track embeddings

## Notes & caveats

- **Language:** lyrics mix Moroccan Darija in Arabic script, Arabizi (Latin +
  numbers), French and English. Normalization is deferred to the NLP phase.
- **Lyrics & copyright:** song lyrics are copyrighted. This repo currently
  contains only **metadata** (titles, IDs, dates). If lyrics are scraped, keep
  them for personal/research use and out of the public repo as appropriate.
- **Respect Genius:** crawl politely (the pipeline rate-limits and is resumable);
  this is for non-commercial research.

## License

Code: MIT. Data/metadata belongs to Genius and the respective rights holders.
