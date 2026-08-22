# FPL History Ingest — Per-Gameweek Stats

## Task summary

Ingest the official FPL `element-summary` endpoint so the tool has real
per-gameweek stats (xG, xA, tackles, ICT, BPS, bonus, etc.) with zero manual
effort and zero Cloudflare. This fills the DB with real stat rows independent
of the still-blocked FBref work.

## Relevant previous context

- `scraper/fpl_api.py` already pulled `bootstrap-static` (players, price,
  ownership) and `fixtures`; it had no per-gameweek history.
- `player_stats` is shaped for FBref per-90 data and stays empty while FBref is
  Cloudflare-blocked (`2026-08-21-17-47-fbref-403-unblock-task.md`).
- This task deliberately does NOT touch FBref or FBref↔FPL ID mapping — those are
  separate, later tasks.

## Changes made

- **`db.py`** — added `fpl_history` table (PK `id`, `player_id` FK →
  `players.id`, `gameweek`, one column per meaningful per-gameweek stat, and
  `UNIQUE(player_id, gameweek)`). Added `upsert_fpl_history(conn, player_id,
  gameweek, **stats)` and `get_fpl_history(conn, player_id, limit=None)`
  mirroring the existing `player_stats` helpers. Administrative/identity keys
  (`element`, `fixture`, `kickoff_time`, `opponent_team`, `transfers_*`,
  `modified`) are skipped — only the stat columns are stored.
- **`scraper/fpl_api.py`** — added `fetch_element_summary(element_id)` (GET,
  timeout, `raise_for_status`), a `HISTORY_STAT_COLUMNS` list of the copied keys,
  `_upsert_history_rows(conn, player_id, history)`, and `sync_history(conn,
  players, sleep_seconds=0.1)`. `sync_history` iterates players (from
  `db.list_players`), fetches each `history`, upserts rows, sleeps between
  requests, and skips a player cleanly on network/parse error (logs a `partial`
  entry, keeps going).
- **`scraper/run.py`** — wired `sync_history` after the existing `sync_players`
  step; logs `fpl_history: ok` (with row count) or `fpl_history: failed`. The
  existing FPL player sync and FBref section are intact.

## Files affected

- `db.py`
- `scraper/fpl_api.py`
- `scraper/run.py`
- `tests/test_scraper.py`

## Technical decisions

- Used a dedicated `fpl_history` table rather than overloading `player_stats`,
  because the two sources have different shapes (`player_stats` = FBref per-90
  totals; `fpl_history` = FPL raw per-gameweek counts).
- Copied only the meaningful stat keys (via `HISTORY_STAT_COLUMNS`) and skipped
  administrative/identity keys, so the schema stays lean and future-proofed
  against API key drift (unknown keys are ignored by the `in` guard).
- `round` is the gameweek number; `was_home` is stored as an INTEGER (SQLite
  boolean), so `True`→1 / `False`→0 on round-trip.
- Kept `sync_history`'s player iterable injected (not DB-bound) so it is testable
  against a synthetic list without network.

## Verification performed

- `python tests/test_scraper.py` → `all tests: OK` (added
  `test_sync_history_upsert_roundtrip` covering upsert, most-recent-first
  ordering, and re-sync-updates-instead-of-duplicates against an in-memory DB).
- Live smoke check: synced 3 players (`Erling Haaland`, `Bruno Borges Fernandes`,
  `Gabriel dos Santos Magalhães`) → 3 rows upserted, correct column set, real
  values present.
- Confirmed GW1 is `is_current=True, finished=False` (deadline 2026-08-21), so
  per-gameweek values are 0 until matches are played — expected, not a defect.

## Final result

`fpl_history` table exists and fills with real per-gameweek rows from the live
API; `tests/test_scraper.py` passes; `scrape_log` records the source. Committed
on branch `fm/fpltool-fpl-history`.

## Known limitations

- A full 599-player sync is slow (~60s at 0.1s sleep) but runs once per gameweek
  via `python -m scraper.run`; it is not yet scheduled/automated.
- Values are 0 for an in-progress gameweek until the matches are played (the API
  returns a placeholder row for the current gameweek).

## Unresolved issues or follow-up work

1. FBref 403 unblock (Cloudflare) — still blocks advanced per-90 stats.
2. FBref↔FPL ID mapping + `detailed_position` — still needed for the true
   position-mirror filter.
3. CSV reading/upload feature on the website — deferred (to be brainstormed).
4. DeepSeek AI integration — phase 3, server-side.
