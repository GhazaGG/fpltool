# Matchup Fixture Resolution — Follow-up

## Task summary

Implemented follow-up #3 from `2026-08-21-09-25-fpl-stats-mvp-implementation.md`:
wire the `_build_matchup` stub in `app.py` so the fixture-matchup view resolves a real
next fixture + opponent club name, instead of always returning "No upcoming fixture found".

## Relevant previous context

- The plan shipped `matchup.get_matchup` and `app.py._build_matchup` as stubs, deferring
  team-id → club-name resolution (fixtures carry `team_h`/`team_a` IDs, not names).
- The plan's sketch assumed `player["fpl_team_id"]` and `next_fixture["opponent_name"]`
  existed — they don't. `players` stores `club` (name), and `fixtures` carries only IDs.

## Changes made

- `matchup.get_matchup(conn, player, fixtures, teams)`:
  - Resolves the player's team id from `player["club"]` via `teams["name_to_id"]`.
  - Derives the opponent id (`team_h` if `team_a` is the player's team, else `team_a`),
    then maps it to a name via `teams["id_to_name"]`.
  - Fixed a mirror-filter bug: the original guard `mirrors is None or ... in mirrors`
    matched every opponent player when no mirror position was defined (FPL `FWD` has no
    mirror key, `detailed_position` is `None` pre-FBref). Now only filters by mirror when
    a mirror is defined; otherwise falls through to the DEF/MID fallback.
- `app.py`:
  - Replaced `_build_matchup` stub with a working implementation that fetches fixtures,
    builds a process-cached team id<->name lookup (`_get_teams`), and delegates to
    `matchup.get_matchup`.
  - Bootstrap teams are fetched once and cached (no per-request bootstrap fetch).

## Files affected

- `matchup.py`, `app.py`

## Technical decisions

- Reused `player["club"]` (already stored from bootstrap) instead of adding an `fpl_team_id`
  column — the club name is the same source and avoids a schema change.
- Kept `fpl_api.get_next_fixture_for_team` (fixtures) as the source of truth rather than
  re-deriving the fixture inside `matchup.py`.

## Verification performed

- Live check: `Erling Haaland` (Man City, FWD) → next fixture `Bournemouth (GW1)`,
  `fallback: True`, 21 DEF/MID candidates (positions `None` — FBref `detailed_position`
  not yet populated; expected per follow-up #2).
- `python tests/test_scraper.py` → `all tests: OK`.
- `TestClient` GET `/`, `/player/1`, `/compare?ids=1,2` → all 200.
- `GET /player/<Haaland id>` renders the "vs Bournemouth" line and the fallback note.

## Final result

Matchup view now shows a real next fixture and opponent candidates. Committed as
`f0891da` and pushed to `origin/feature/fpl-stats-mvp`.

## Known limitations

- Opponent candidate `detailed_position` is still `None` until FBref↔FPL mapping (#2) is
  done, so mirror-position filtering (LW→RB/LB etc.) is inactive in practice; the DEF/MID
  fallback path is what renders today.

## Unresolved issues or follow-up work

1. FBref 403 unblock (Cloudflare) — blocks all advanced stats.
2. FBref↔FPL ID mapping (`players.fbref_id`) + `detailed_position` — needed for the true
   position-mirror filter rather than the fallback.
