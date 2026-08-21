# fpltool

FPL (Fantasy Premier League) player stats tool. Personal MVP for the 2026/27
season — browse and compare EPL player advanced per-90 stats that FotMob/
Livescore don't expose (key passes/90, progressive passes/carries/90, tackles
won/90, xG/xA), plus a fixture matchup view (attacker profile vs opponent's
positional defensive form).

Full design: `docs/superpowers/specs/2026-08-21-fpl-stats-design.md` — read
it before making architectural changes.

## Stack

Single Python process. FastAPI + Jinja2 (server-rendered), SQLite. No
frontend framework, no background workers — scraper runs on-demand
(`python -m scraper.run`), web app only reads from the DB.

## Structure

- `scraper/fpl_api.py` — official FPL API (free, stable)
- `scraper/fbref.py` — FBref per-90 stats (scraped, fragile — wrap each table
  parse in try/except, log failures to `scrape_log`, never crash the whole run)
- `db.py` — SQLite schema + queries
- `app.py` — routes + rendering
- `data/fpl.db` — SQLite file (don't commit)

## Conventions

- Lazy/ponytail rules apply: stdlib and already-used deps first
  (`pandas.read_html` for FBref tables), no new dependency without a reason,
  no unrequested abstraction.
- Per-90 stats: `total ÷ minutes × 90`; `minutes == 0` → `None`, never divide
  by zero.
- No computed matchup score/ranking — show attacker vs opponent stats
  side-by-side, captain judges. See spec for why (non-goals).
- Non-trivial logic (parsing, per-90 calc, position-mirror lookup, rolling
  averages) gets one `assert`-based test in `test_scraper.py` — no test
  framework.

## Non-goals (v1)

Heatmaps, transfer/captain optimizer, literal head-to-head player history,
predicted-lineup scraping, multi-season data, public-traffic hosting. See
spec for rationale before reconsidering any of these.
