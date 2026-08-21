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

- Fixture matchup view: for a player's next fixture, surface the attacking
  profile of the player next to the defensive profile of the opponent(s) in
  the mirrored position, so the captain can judge favorable matchups (e.g. an
  in-form winger against a fullback in poor recent defensive form) without an
  automated score.

## Non-goals (v1)

- Heatmaps (player touch/event coordinate data) — no affordable, stable source
  identified; revisit if a legitimate provider is found.
- Transfer/captain recommendation or optimization — stats browsing, compare,
  and matchup view only; decisions and judgment stay manual, no computed
  matchup score/ranking.
- Literal head-to-head history between two named players — sample size per
  pair is too small per season to be statistically meaningful. Matchup is
  profile-vs-profile (attacker stats vs opponent's positional defensive
  stats), not player-vs-player history.
- Predicted starting XI scraping — position-channel heuristic (below) uses
  data already planned instead of a new lineup-prediction source.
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

- `players` — id, name, club, position, detailed_position (FBref granular tag:
  LW/RW/LB/RB/CB/CM/etc, used for matchup mirroring), fpl_id, fbref_id, price,
  ownership_pct, total_points
- `player_stats` — player_id, gameweek, minutes, key_passes_p90,
  progressive_passes_p90, progressive_carries_p90, tackles_won_p90,
  dribbled_past_p90, aerial_duels_won_pct, xG, xA
- `scrape_log` — timestamp, source, status (tracks last successful refresh per
  source, since FBref scraping is fragile)

No new table for rolling form or fixtures: rolling 5-game defensive averages
are computed at query time from `player_stats` (AVG of the 5 most recent
gameweek rows), and next-fixture lookup reads directly from the FPL API's
`fixtures/` endpoint (team_h, team_a, event, kickoff_time) via `fpl_api.py`.

Per-90 stats are computed as `total ÷ minutes × 90` when FBref doesn't expose
them directly; `minutes == 0` yields `None` (no divide-by-zero).

## Components

1. `scraper/fpl_api.py` — GET `bootstrap-static/`, upsert players + price +
   ownership.
2. `scraper/fbref.py` — fetch FBref Premier League stat pages, parse tables via
   `pandas.read_html`.
3. `app.py` routes:
   - `/` — list, search, filter by position
   - `/player/<id>` — full stat profile, plus a "next fixture" section showing
     the player's relevant attacking per-90 stats next to the rolling
     5-game defensive per-90 stats of the opponent's players in the mirrored
     position (see Fixture matchup below)
   - `/compare?ids=1,2,3` — 2–3 players side-by-side, including their
     respective matchup sections

## Fixture matchup (position-channel heuristic)

Rather than literal player-vs-player history (too little data per pair per
season) or scraping predicted lineups (unstable until ~1hr pre-kickoff, too
late for transfer decisions), matchup uses a static position-mirror lookup in
code:

| Attacker position | Mirrored opponent position |
|---|---|
| LW / RW | RB / LB (same flank) |
| ST / FW | CB |
| CM / AM | CM / DM |

For a player's next unplayed fixture (from `fixtures/`), the opponent's squad
is filtered to players at the mirrored `detailed_position` with the most
minutes played, and their rolling 5-game defensive stats (tackles won%,
dribbled past/90, aerial duels won%) are shown beside the attacker's own
per-90 attacking stats. No score or ranking is computed — the captain judges.

If no opponent player matches the mirrored position (e.g. a back-three
formation with no traditional fullback), fall back to showing all opponent
DEF/MID players sorted by minutes played, flagged "no clear mirror position
found".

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
- Rolling 5-game average calculation is correct for a known stats sequence.
- Position-mirror lookup returns the expected opponent position for known
  inputs (LW → RB/LB, ST → CB, etc.), and the no-match fallback triggers when
  the opponent squad has no player in the mirrored position.

## Upgrade path to public launch

- Storage: SQLite → Postgres (schema unchanged).
- Add a JSON API layer beside the existing Jinja2 routes (scraper and data
  model unchanged).
- Add scrape rate-limiting/backoff hardening and auth if needed.
