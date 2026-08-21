# FPL Player Stats Tool — Design Spec

**Date:** 2026-08-21
**Status:** Draft, approved by captain for planning

## Background

FotMob, Livescore, and similar apps expose only surface-level stats (goals, assists,
pass accuracy). Fantasy Premier League (FPL) players need per-90 advanced metrics
(key passes/90, progressive passes/carries/90, tackles won/90, xG, xA) to make
informed transfer decisions. No consumer tool surfaces this in one place.

## Goals

- Personal MVP for the 2026/27 season: browse and compare EPL player advanced
  per-90 stats.
- Built so a public launch next season is a storage/API swap, not a rewrite.

## Non-goals (v1)

- Heatmaps (player touch/event coordinate data) — no affordable, stable source
  identified; revisit if a legitimate provider is found.
- Transfer/captain recommendation or optimization — stats browsing and
  side-by-side compare only, decisions stay manual.
- Historical/multi-season data — current season only.
- Multi-user auth, hosting for public traffic — out of scope until public launch.

## Data sources

| Source | Provides | Access |
|---|---|---|
| Official FPL API (`fantasy.premierleague.com/api/`) | price, ownership%, total points, ICT index | Free, public, stable |
| FBref (Opta-sourced) | per-90 advanced stats: key passes, progressive passes/carries, tackles won, xG, xA | Free, scraped (no official API) — community-tested via `pandas.read_html`, but fragile to site structure changes |

FBref and FPL API use different player IDs — a `players` table stores both IDs
per row (mapping built once at season start, not re-derived every scrape).

## Architecture

Single Python process, three responsibilities split by module (not separate
services):

```
fpltool/
├── scraper/
│   ├── fpl_api.py       # fetch from fantasy.premierleague.com/api/
│   ├── fbref.py         # fetch + parse per-90 stat tables from FBref
│   └── run.py           # entrypoint: fetch all, upsert into DB
├── db.py                 # SQLite schema + query helpers
├── app.py                 # FastAPI: routes + Jinja2 rendering
├── templates/             # player list, player detail, compare
└── data/fpl.db             # SQLite file
```

- Scraper runs on-demand (`python -m scraper.run`), not a long-lived background
  process — weekly refresh (per gameweek) is sufficient.
- Web app only reads from SQLite; it never calls FBref directly, so browsing is
  always fast and never rate-limited by page views.

## Data model (SQLite)

- `players` — id, name, club, position, fpl_id, fbref_id, price, ownership_pct,
  total_points
- `player_stats` — player_id, gameweek, minutes, key_passes_p90,
  progressive_passes_p90, progressive_carries_p90, tackles_won_p90, xG, xA
- `scrape_log` — timestamp, source, status (tracks last successful refresh per
  source, since FBref scraping is fragile)

Per-90 stats are computed as `total ÷ minutes × 90` when FBref doesn't expose
them directly; `minutes == 0` yields `None` (no divide-by-zero).

## Components

1. `scraper/fpl_api.py` — GET `bootstrap-static/`, upsert players + price +
   ownership.
2. `scraper/fbref.py` — fetch FBref Premier League stat pages, parse tables via
   `pandas.read_html`.
3. `app.py` routes:
   - `/` — list, search, filter by position
   - `/player/<id>` — full stat profile
   - `/compare?ids=1,2,3` — 2–3 players side-by-side

## Error handling

- FBref table structure can change without notice → each table parsed in its
  own try/except; one failing table is skipped and logged to `scrape_log`,
  not a run-wide crash.
- Rate limiting: `time.sleep()` between requests; on HTTP 429, stop the run and
  log it — retried manually next run, no automatic retry logic.
- Unmapped players (FBref ID not found for an FPL player) are logged as
  "unmapped" explicitly, never silently dropped.

## Testing

One `test_scraper.py`, plain `assert`-based (no framework):
- A saved small FBref HTML table fixture; assert the parser extracts expected
  values.
- Per-90 calculation, including the `minutes == 0` edge case.

## Upgrade path to public launch

- Storage: SQLite → Postgres (schema unchanged).
- Add a JSON API layer beside the existing Jinja2 routes (scraper and data
  model unchanged).
- Add scrape rate-limiting/backoff hardening and auth if needed.
