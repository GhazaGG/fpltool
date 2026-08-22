# CSV Reading Feature — Pending Task Note

## Task summary

Placeholder/notes for the next work session: design and build the CSV
reading/upload feature for the website. The tool needs a way to ingest FBref
data (and possibly other sources) via CSV, since FBref is Cloudflare-blocked and
cannot be scraped directly. **Not implemented yet** — recorded so tomorrow's
session starts with context.

## Relevant previous context

- FBref is Cloudflare-blocked (fingerprint detection, not headers/captcha) — see
  `2026-08-21-17-47-fbref-403-unblock-task.md`. Manual CSV download from FBref is
  the accepted fallback.
- `fpl_history` ingest shipped and merged (PR #2) — the FPL per-gameweek stats
  now flow automatically. CSV is for the FBref per-90 stats that still cannot be
  fetched programmatically.
- `player_stats` is the target table for FBref per-90 data (key passes,
  progressive carries, tackles, aerial duels, xG/xA). It is currently empty.

## What the feature must do (draft, not final)

- Accept an uploaded CSV (FBref table export, e.g. "passing", "defense") through
  the website.
- Parse it into the existing `player_stats` shape (mirror the per-90 math already
  in `scraper/fbref.py`: `parse_passing_table`, `parse_defense_table`, `calc.per90`).
- Attach rows to players. **Open problem**: FBref IDs vs FPL IDs. `players.fbref_id`
  is currently `NULL` for everyone — the FBref↔FPL ID mapping is a separate,
  unfinished task. CSV ingest must handle this (either map by name, or require the
  mapping task first).
- Handle the full stat set the user wants ("SEMUA STATS YANG ADA" — shoot, defense,
  tackle, xG, xA, pass %, key passes, etc.), not just the 2 tables currently in
  `STAT_PAGES`.

## Open decisions for the brainstorm

1. **Upload vs paste vs file-path** — website upload field, drag-drop, or just
   point the tool at a local file path?
2. **Parser scope** — extend `scraper/fbref.py` to cover all ~7 FBref tables
   (passing, shooting, defense, possession, passing-types, goal/shot-creation,
   misc), or start with the 2 existing and grow?
3. **ID mapping dependency** — does CSV ingest block on the FBref↔FPL mapping
   task, or do we map by player name as an interim?
4. **Validation** — how to reject malformed/wrong-table CSVs gracefully, and show
   a summary of what got imported (rows matched vs unmatched).

## Files likely affected (to confirm when designing)

- `app.py` — new upload route + template.
- `templates/` — upload UI.
- `scraper/fbref.py` (or a new `scraper/csv_ingest.py`) — parsing.
- `db.py` — possibly a helper for batch upserting `player_stats` from CSV.
- `tests/test_scraper.py` — CSV parse/ingest tests.

## Unresolved issues or follow-up work

1. Brainstorm the CSV feature design (this is the explicit next step).
2. FBref↔FPL ID mapping (`players.fbref_id` + `detailed_position`) — still a
   prerequisite for attaching FBref stats cleanly.
3. DeepSeek AI integration — phase 3, server-side.
