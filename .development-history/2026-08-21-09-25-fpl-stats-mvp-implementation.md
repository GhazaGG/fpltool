# FPL Stats Tool MVP — Implementation

## Task summary

Executed the full implementation plan in `docs/superpowers/plans/2026-08-21-fpl-stats-mvp.md`
(spec: `docs/superpowers/specs/2026-08-21-fpl-stats-design.md`). Built the single-process
Python MVP: SQLite schema, FPL + FBref scrapers, stat-math utilities, and a FastAPI web
layer for browsing/comparing players and a fixture-matchup view.

## Relevant previous context

- Branch `feature/fpl-stats-mvp` already existed with only docs (design spec, plan, CLAUDE.md).
  No prior implementation or `.development-history` existed.
- Plan's known limitations carried forward: FBref↔FPL ID mapping is assumed pre-populated;
  `app.py` matchup resolution stubbed; FBref table/column names assumed, not live-verified.

## Changes made

1. **Task 1** — Scaffolding: `requirements.txt`, `db.py` (schema + upsert/query helpers),
   `.gitignore`, `data/.gitkeep`, `tests/__init__.py`.
2. **Task 2** — `calc.py` (`per90`, `rolling_avg`, `mirror_positions`) + `tests/test_scraper.py`.
3. **Task 3** — `scraper/fpl_api.py` (bootstrap-static, fixtures, sync_players).
4. **Task 4** — `scraper/fbref.py` (`fetch_table`, `parse_passing_table`, `parse_defense_table`)
   + test fixture + extended tests.
5. **Task 5** — `scraper/run.py` orchestration entrypoint.
6. **Task 6** — `matchup.py`, `app.py`, four Jinja2 templates.

## Files affected

- New: `requirements.txt`, `.gitignore`, `db.py`, `calc.py`, `matchup.py`, `app.py`,
  `data/.gitkeep`, `tests/__init__.py`, `tests/test_scraper.py`,
  `tests/fixtures/fbref_passing_sample.html`, `scraper/__init__.py`, `scraper/fpl_api.py`,
  `scraper/fbref.py`, `scraper/run.py`, `templates/{base,players,player_detail,compare}.html`.

## Technical decisions

- **Test import fix:** plan's `tests/test_scraper.py` imported `fbref` directly, but the module
  lives under `scraper/`. Changed to `from scraper import fbref` to match the package layout
  used by `run.py`. The `calc`/`db` modules stay top-level, so their direct imports were left
  as planned.
- **Deps:** `pandas`/`lxml`/`fastapi`/`uvicorn`/`jinja2` were not installed; installed via pip
  into the global Python 3.13 interpreter (no venv used — see Known limitations).

## Verification performed

- `db.py` in-memory smoke check: upsert player + stats, prints expected dicts — passed.
- `python tests/test_scraper.py` — `all tests: OK` (per90, rolling_avg, mirror_positions,
  FBref passing-table parsing, fetch_table failure → None).
- FPL live smoke check: `fetch_bootstrap()` returned 599 players; `sync_players` upserted 599;
  sample rows correct (Haaland 15.5m FWD, Bruno Fernandes 12.0m MID).
- `python -m scraper.run`: completed without unhandled exception; `scrape_log` shows
  `fpl_api: ok (synced 599)`, `fbref_passing: failed`, `fbref_defense: failed`.
- FastAPI: `TestClient` GET `/`, `/player/1`, `/compare?ids=1,2` all returned 200.

## Final result

All 6 plan tasks implemented and committed (6 commits on `feature/fpl-stats-mvp`). Core loop
works end-to-end for FPL data; web layer serves 200s.

## Known limitations

- **FBref returns HTTP 403** (Cloudflare block) regardless of User-Agent/header set tested.
  `fetch_table` correctly returns `None` and `run.py` logs per-source failure without crashing —
  but no FBref advanced stats are actually ingested until the block is worked around. This is
  a data-source/access problem, not a code defect.
- **FBref↔FPL ID mapping** (`players.fbref_id`) is not populated — plan assumes a one-time
  semi-manual mapping step that is out of scope for this plan's code. Until mapped, the FBref
  stats path in `run.py` cannot attach stats even once FBref is reachable.
- **`app.py._build_matchup` is a stub** (returns `next_fixture: None`). Fixtures carry team IDs,
  not club names; resolving `team_id → club name` needs a cached bootstrap team list. The matchup
  section therefore renders "No upcoming fixture found" until this follow-up lands.
- **No virtualenv** — deps installed into the global interpreter. Revisit with `python -m venv`
  if this becomes anything other than a personal tool.
- `data/fpl.db` is gitignored (created during the run smoke check).

## Unresolved issues or follow-up work

1. Resolve FBref 403 (Cloudflare) — e.g. a rotating/full browser profile, a proxy, or an
   alternative source. Then verify `STAT_PAGES`/`*_COLUMNS` constants against the live page
   (plan assumed names, unverified).
2. Wire the one-time FBref↔FPL ID mapping so `run.py` can attach stats.
3. Implement `_build_matchup` fully: cache bootstrap team list, resolve opponent club name,
   attach `opponent_name`/`event` to the fixture dict, then call `matchup.get_matchup`.
4. Add remaining FBref tables (possession → progressive_carries; misc/standard → xG/xA/
   aerial_duels_won_pct) using the established `fetch_table`/`parse_*` pattern.
