# FPL Player Stats Tool — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the personal MVP described in `docs/superpowers/specs/2026-08-21-fpl-stats-design.md` — a single-process Python app that scrapes FPL + FBref data into SQLite and serves player stat browsing, comparison, and a fixture matchup view.

**Architecture:** One Python process. `scraper/` fetches from the FPL API and FBref and upserts into SQLite via `db.py`. `calc.py` holds pure stat-math functions (per-90, rolling average, position-mirror lookup) used by both the scraper and the web layer. `app.py` (FastAPI + Jinja2) only reads from SQLite — it never calls FBref directly.

**Tech Stack:** Python 3.11+, FastAPI, Jinja2, `requests`, `pandas` + `lxml` (for `pandas.read_html`), `uvicorn`, stdlib `sqlite3`. No test framework — plain `assert`-based checks in `tests/test_scraper.py`.

## Global Constraints

- Per-90 stats: `total ÷ minutes × 90`; `minutes == 0` → `None`, never divide by zero (spec: Data model).
- No computed matchup score/ranking — attacker and opponent stats are shown side-by-side only (spec: Non-goals).
- Scraper failures are per-table/per-source: one failing FBref table is skipped and logged to `scrape_log`, never crashes the whole run (spec: Error handling).
- Unmapped players (no FBref ID match) are logged explicitly, never silently dropped (spec: Error handling).
- No new dependency beyond what's listed in Tech Stack above without a reason (ponytail: lazy/YAGNI).
- Only `tests/test_scraper.py` is required by spec (per90 calc, rolling average, position-mirror lookup + fallback, FBref table parsing) — no test framework, no per-function test suites beyond this.

---

## File Structure

```
fpltool/
├── requirements.txt
├── db.py                    # SQLite schema + connection + upsert/query helpers
├── calc.py                  # per90(), rolling_avg(), mirror_positions() — pure functions
├── matchup.py                # assembles matchup data using calc.py + db.py + fpl_api fixtures
├── scraper/
│   ├── __init__.py
│   ├── fpl_api.py            # official FPL API: bootstrap-static, fixtures, sync_players
│   ├── fbref.py               # FBref table fetch + parse (fragile, isolated column mapping)
│   └── run.py                  # orchestrates fpl_api + fbref, error handling, scrape_log
├── app.py                     # FastAPI routes + Jinja2 rendering
├── templates/
│   ├── base.html
│   ├── players.html            # "/" list + search + filter
│   ├── player_detail.html       # "/player/{id}" + matchup section
│   └── compare.html              # "/compare?ids=1,2,3"
├── tests/
│   ├── test_scraper.py           # the one required test file (assert-based)
│   └── fixtures/
│       └── fbref_passing_sample.html
└── data/
    └── .gitkeep                    # fpl.db lives here, gitignored
```

---

### Task 1: Project scaffolding + DB schema

**Files:**
- Create: `requirements.txt`
- Create: `db.py`
- Create: `.gitignore` (append `data/*.db`)
- Create: `data/.gitkeep`
- Create: `tests/__init__.py` (empty)

**Interfaces:**
- Produces: `db.get_connection(db_path="data/fpl.db") -> sqlite3.Connection` (row_factory=`sqlite3.Row`)
- Produces: `db.init_db(conn) -> None`
- Produces: `db.upsert_player(conn, fpl_id, fbref_id, name, club, position, detailed_position, price, ownership_pct, total_points) -> int` (returns player row id; upserts by `fpl_id`)
- Produces: `db.upsert_player_stats(conn, player_id, gameweek, **stats) -> None` (upserts by `(player_id, gameweek)`; `stats` keys match `player_stats` columns below)
- Produces: `db.log_scrape(conn, source, status, detail=None) -> None`
- Produces: `db.get_player(conn, player_id) -> dict | None`
- Produces: `db.list_players(conn, position=None, search=None) -> list[dict]`
- Produces: `db.get_player_stats(conn, player_id, limit=None) -> list[dict]` (ordered by `gameweek` DESC)

- [ ] **Step 1: Create `requirements.txt`**

```
fastapi
uvicorn[standard]
jinja2
requests
pandas
lxml
```

- [ ] **Step 2: Write `db.py` with schema + connection helper**

```python
"""SQLite schema and query helpers. Single source of truth for the DB shape."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fpl_id INTEGER UNIQUE NOT NULL,
    fbref_id TEXT UNIQUE,
    name TEXT NOT NULL,
    club TEXT NOT NULL,
    position TEXT NOT NULL,
    detailed_position TEXT,
    price REAL,
    ownership_pct REAL,
    total_points INTEGER
);

CREATE TABLE IF NOT EXISTS player_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id),
    gameweek INTEGER NOT NULL,
    minutes INTEGER,
    key_passes_p90 REAL,
    progressive_passes_p90 REAL,
    progressive_carries_p90 REAL,
    tackles_won_p90 REAL,
    dribbled_past_p90 REAL,
    aerial_duels_won_pct REAL,
    xG REAL,
    xA REAL,
    UNIQUE(player_id, gameweek)
);

CREATE TABLE IF NOT EXISTS scrape_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT
);
"""


def get_connection(db_path="data/fpl.db"):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()


def upsert_player(conn, fpl_id, fbref_id, name, club, position,
                   detailed_position, price, ownership_pct, total_points):
    conn.execute(
        """
        INSERT INTO players (fpl_id, fbref_id, name, club, position,
                              detailed_position, price, ownership_pct, total_points)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(fpl_id) DO UPDATE SET
            fbref_id=excluded.fbref_id, name=excluded.name, club=excluded.club,
            position=excluded.position, detailed_position=excluded.detailed_position,
            price=excluded.price, ownership_pct=excluded.ownership_pct,
            total_points=excluded.total_points
        """,
        (fpl_id, fbref_id, name, club, position, detailed_position,
         price, ownership_pct, total_points),
    )
    conn.commit()
    row = conn.execute("SELECT id FROM players WHERE fpl_id = ?", (fpl_id,)).fetchone()
    return row["id"]


def upsert_player_stats(conn, player_id, gameweek, **stats):
    cols = ["player_id", "gameweek"] + list(stats.keys())
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{k}=excluded.{k}" for k in stats.keys())
    values = [player_id, gameweek] + list(stats.values())
    conn.execute(
        f"""
        INSERT INTO player_stats ({", ".join(cols)})
        VALUES ({placeholders})
        ON CONFLICT(player_id, gameweek) DO UPDATE SET {updates}
        """,
        values,
    )
    conn.commit()


def log_scrape(conn, source, status, detail=None):
    conn.execute(
        "INSERT INTO scrape_log (timestamp, source, status, detail) VALUES (datetime('now'), ?, ?, ?)",
        (source, status, detail),
    )
    conn.commit()


def get_player(conn, player_id):
    row = conn.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()
    return dict(row) if row else None


def list_players(conn, position=None, search=None):
    query = "SELECT * FROM players WHERE 1=1"
    params = []
    if position:
        query += " AND position = ?"
        params.append(position)
    if search:
        query += " AND name LIKE ?"
        params.append(f"%{search}%")
    query += " ORDER BY total_points DESC"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def get_player_stats(conn, player_id, limit=None):
    query = "SELECT * FROM player_stats WHERE player_id = ? ORDER BY gameweek DESC"
    if limit:
        query += f" LIMIT {int(limit)}"
    return [dict(r) for r in conn.execute(query, (player_id,)).fetchall()]
```

- [ ] **Step 3: Manual smoke check** (no test framework needed for pure CREATE TABLE DDL — ponytail: trivial, no test)

Run:
```bash
python -c "
import db
conn = db.get_connection(':memory:')
db.init_db(conn)
pid = db.upsert_player(conn, 1, 'abc', 'Test Player', 'Arsenal', 'MID', 'RW', 8.5, 12.3, 50)
db.upsert_player_stats(conn, pid, 1, minutes=90, key_passes_p90=2.0)
print(db.get_player(conn, pid))
print(db.get_player_stats(conn, pid))
"
```
Expected: prints the upserted player dict and one stats row, no errors.

- [ ] **Step 4: Commit**

```bash
git add requirements.txt db.py .gitignore data/.gitkeep tests/__init__.py
git commit -m "feat: project scaffolding and SQLite schema"
```

---

### Task 2: Stats utility functions (`calc.py`)

**Files:**
- Create: `calc.py`
- Create: `tests/test_scraper.py` (starts here, grows in later tasks)

**Interfaces:**
- Consumes: nothing (pure functions, no I/O)
- Produces: `calc.per90(total, minutes) -> float | None`
- Produces: `calc.rolling_avg(values: list[float | None], window: int = 5) -> float | None`
- Produces: `calc.MIRROR_POSITIONS: dict[str, list[str]]`
- Produces: `calc.mirror_positions(position: str) -> list[str] | None`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_scraper.py
"""Assert-based checks for fpltool's scraping/calc logic. Run directly: python tests/test_scraper.py"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import calc


def test_per90():
    assert calc.per90(total=4, minutes=180) == 2.0
    assert calc.per90(total=1, minutes=90) == 1.0
    assert calc.per90(total=5, minutes=0) is None


def test_rolling_avg():
    # most recent 5 of a longer list, in the order given (caller passes most-recent-first)
    assert calc.rolling_avg([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], window=5) == 3.0  # avg(1..5)
    assert calc.rolling_avg([2.0, None, 4.0], window=5) == 3.0  # None values skipped
    assert calc.rolling_avg([], window=5) is None
    assert calc.rolling_avg([None, None], window=5) is None


def test_mirror_positions():
    assert calc.mirror_positions("LW") == ["RB", "LB"]
    assert calc.mirror_positions("RW") == ["RB", "LB"]
    assert calc.mirror_positions("ST") == ["CB"]
    assert calc.mirror_positions("CM") == ["CM", "DM"]
    assert calc.mirror_positions("GKP") is None  # no mirror defined -> caller falls back


if __name__ == "__main__":
    test_per90()
    test_rolling_avg()
    test_mirror_positions()
    print("calc tests: OK")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python tests/test_scraper.py`
Expected: `ModuleNotFoundError: No module named 'calc'` (file doesn't exist yet)

- [ ] **Step 3: Write minimal implementation**

```python
# calc.py
"""Pure stat-math functions: no I/O, no DB, no network. Shared by scraper and web layer."""

MIRROR_POSITIONS = {
    "LW": ["RB", "LB"],
    "RW": ["RB", "LB"],
    "ST": ["CB"],
    "FW": ["CB"],
    "CM": ["CM", "DM"],
    "AM": ["CM", "DM"],
}


def per90(total, minutes):
    if not minutes:
        return None
    return total / minutes * 90


def rolling_avg(values, window=5):
    recent = [v for v in values[:window] if v is not None]
    if not recent:
        return None
    return sum(recent) / len(recent)


def mirror_positions(position):
    return MIRROR_POSITIONS.get(position)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python tests/test_scraper.py`
Expected: `calc tests: OK`

- [ ] **Step 5: Commit**

```bash
git add calc.py tests/test_scraper.py
git commit -m "feat: add per90/rolling_avg/mirror_positions stat utilities"
```

---

### Task 3: FPL official API scraper (`scraper/fpl_api.py`)

**Files:**
- Create: `scraper/__init__.py` (empty)
- Create: `scraper/fpl_api.py`

**Interfaces:**
- Consumes: `db.upsert_player` (Task 1)
- Produces: `fpl_api.BASE_URL: str`
- Produces: `fpl_api.fetch_bootstrap() -> dict` (raw JSON from `bootstrap-static/`)
- Produces: `fpl_api.fetch_fixtures() -> list[dict]` (raw JSON from `fixtures/`)
- Produces: `fpl_api.sync_players(conn, bootstrap_data) -> int` (returns count of players upserted)
- Produces: `fpl_api.get_next_fixture_for_team(fixtures, team_id) -> dict | None`
- Produces: `fpl_api.ELEMENT_TYPE_TO_POSITION: dict[int, str]` (FPL's `element_type` → GKP/DEF/MID/FWD)

FPL API has no advanced/detailed position data — `detailed_position` stays `None` here; it's filled in by the FBref sync in Task 4 via `fbref_id` match.

- [ ] **Step 1: Write `scraper/fpl_api.py`**

```python
# scraper/fpl_api.py
"""Official FPL API — free, public, stable. Provides price/ownership/points, not advanced stats."""
import requests

BASE_URL = "https://fantasy.premierleague.com/api/"

ELEMENT_TYPE_TO_POSITION = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}


def fetch_bootstrap():
    resp = requests.get(BASE_URL + "bootstrap-static/", timeout=15)
    resp.raise_for_status()
    return resp.json()


def fetch_fixtures():
    resp = requests.get(BASE_URL + "fixtures/", timeout=15)
    resp.raise_for_status()
    return resp.json()


def sync_players(conn, bootstrap_data):
    import db

    teams_by_id = {t["id"]: t["name"] for t in bootstrap_data["teams"]}
    count = 0
    for el in bootstrap_data["elements"]:
        db.upsert_player(
            conn,
            fpl_id=el["id"],
            fbref_id=None,
            name=f"{el['first_name']} {el['second_name']}",
            club=teams_by_id[el["team"]],
            position=ELEMENT_TYPE_TO_POSITION[el["element_type"]],
            detailed_position=None,
            price=el["now_cost"] / 10,
            ownership_pct=float(el["selected_by_percent"]),
            total_points=el["total_points"],
        )
        count += 1
    return count


def get_next_fixture_for_team(fixtures, team_id):
    upcoming = [
        f for f in fixtures
        if not f["finished"] and (f["team_h"] == team_id or f["team_a"] == team_id)
    ]
    if not upcoming:
        return None
    return min(upcoming, key=lambda f: f["event"] or float("inf"))
```

Note: `upsert_player` currently requires `fbref_id` as a non-optional positional-friendly arg but accepts `None` — the FBref sync in Task 4 re-upserts the same `fpl_id` row with the resolved `fbref_id` and `detailed_position` filled in (the `ON CONFLICT` clause in Task 1 updates all fields, so this is safe to call twice).

- [ ] **Step 2: Manual smoke check against the live API** (network call — not part of the required `test_scraper.py`, spec scopes that file to parsing/calc logic only)

Run:
```bash
python -c "
import scraper.fpl_api as fpl_api
import db
conn = db.get_connection(':memory:')
db.init_db(conn)
data = fpl_api.fetch_bootstrap()
print('players in bootstrap:', len(data['elements']))
count = fpl_api.sync_players(conn, data)
print('synced:', count)
print(db.list_players(conn)[:2])
"
```
Expected: prints a player count > 0 and two sample player dicts with `position` set to one of GKP/DEF/MID/FWD.

- [ ] **Step 3: Commit**

```bash
git add scraper/__init__.py scraper/fpl_api.py
git commit -m "feat: FPL official API scraper (players, fixtures)"
```

---

### Task 4: FBref scraper + parser (`scraper/fbref.py`)

**Files:**
- Create: `scraper/fbref.py`
- Create: `tests/fixtures/fbref_passing_sample.html`
- Modify: `tests/test_scraper.py` (add FBref parsing tests)

**Interfaces:**
- Consumes: `calc.per90` (Task 2, for stats FBref doesn't expose directly)
- Produces: `fbref.STAT_PAGES: dict[str, dict]` (category → `{"url": str, "table_id": str}`)
- Produces: `fbref.fetch_table(url, table_id) -> "pandas.DataFrame | None"` (returns `None` on any failure — network, missing table, parse error)
- Produces: `fbref.parse_passing_table(df) -> list[dict]` (each dict has `fbref_id`, `key_passes_p90`, `progressive_passes_p90`)
- Produces: `fbref.parse_defense_table(df) -> list[dict]` (each dict has `fbref_id`, `tackles_won_p90`, `dribbled_past_p90`)

FBref's live table/column names can drift — that's why `fetch_table` returns raw data and the `parse_*` functions isolate the column-name mapping in one place near the top of the file (a single constant to edit if FBref changes its headers), rather than scattering column lookups through parsing logic.

- [ ] **Step 1: Create the test fixture**

```html
<!-- tests/fixtures/fbref_passing_sample.html -->
<table id="stats_passing">
  <thead>
    <tr><th>Player</th><th data-stat="player_id">Player ID</th><th>Min</th><th>KP</th><th>PrgP</th></tr>
  </thead>
  <tbody>
    <tr>
      <td>Bukayo Saka</td><td data-stat="player_id">abc123</td><td>900</td><td>20</td><td>45</td>
    </tr>
    <tr>
      <td>Declan Rice</td><td data-stat="player_id">def456</td><td>0</td><td>0</td><td>0</td>
    </tr>
  </tbody>
</table>
```

- [ ] **Step 2: Write the failing tests**

Append to `tests/test_scraper.py`:

```python
import pandas as pd
import fbref


def test_parse_passing_table():
    df = pd.read_html("tests/fixtures/fbref_passing_sample.html", extract_links="body")[0]
    # extract_links gives (text, href) tuples for linked cells; flatten to plain values for this table's needs
    df.columns = ["player", "fbref_id", "minutes", "key_passes", "progressive_passes"]
    df["fbref_id"] = df["fbref_id"].apply(lambda v: v[0] if isinstance(v, tuple) else v)
    for col in ["minutes", "key_passes", "progressive_passes"]:
        df[col] = df[col].apply(lambda v: v[0] if isinstance(v, tuple) else v).astype(float)

    rows = fbref.parse_passing_table(df)

    saka = next(r for r in rows if r["fbref_id"] == "abc123")
    assert saka["key_passes_p90"] == 2.0       # 20 / 900 * 90
    assert saka["progressive_passes_p90"] == 4.5  # 45 / 900 * 90

    rice = next(r for r in rows if r["fbref_id"] == "def456")
    assert rice["key_passes_p90"] is None      # 0 minutes -> no divide-by-zero
    assert rice["progressive_passes_p90"] is None


def test_fetch_table_returns_none_on_failure():
    result = fbref.fetch_table("https://not-a-real-fbref-url.invalid/x", "stats_passing")
    assert result is None


if __name__ == "__main__":
    test_per90()
    test_rolling_avg()
    test_mirror_positions()
    test_parse_passing_table()
    test_fetch_table_returns_none_on_failure()
    print("all tests: OK")
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python tests/test_scraper.py`
Expected: `ModuleNotFoundError: No module named 'fbref'`

- [ ] **Step 4: Write minimal implementation**

```python
# scraper/fbref.py
"""FBref scraper. Fragile by nature (no official API) — isolate column-name assumptions
here so a site structure change only requires editing the constants below, not the
parsing logic. Verify table_id and column names against the live page before first
real run; FBref occasionally renames/reorders columns between seasons."""
import time
import requests
import pandas as pd
import calc

STAT_PAGES = {
    "passing": {
        "url": "https://fbref.com/en/comps/9/passing/Premier-League-Stats",
        "table_id": "stats_passing",
    },
    "defense": {
        "url": "https://fbref.com/en/comps/9/defense/Premier-League-Stats",
        "table_id": "stats_defense",
    },
}

# Column name assumptions, isolated for easy updates if FBref changes headers.
PASSING_COLUMNS = {"player_id": "fbref_id", "minutes": "minutes", "key_passes": "key_passes",
                    "progressive_passes": "progressive_passes"}
DEFENSE_COLUMNS = {"player_id": "fbref_id", "minutes": "minutes", "tackles_won": "tackles_won",
                    "dribbled_past": "dribbled_past"}


def fetch_table(url, table_id):
    try:
        resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        tables = pd.read_html(resp.text, attrs={"id": table_id})
        if not tables:
            return None
        return tables[0]
    except Exception:
        return None


def parse_passing_table(df):
    rows = []
    for _, row in df.iterrows():
        minutes = row["minutes"]
        rows.append({
            "fbref_id": row["fbref_id"],
            "key_passes_p90": calc.per90(row["key_passes"], minutes),
            "progressive_passes_p90": calc.per90(row["progressive_passes"], minutes),
        })
    return rows


def parse_defense_table(df):
    rows = []
    for _, row in df.iterrows():
        minutes = row["minutes"]
        rows.append({
            "fbref_id": row["fbref_id"],
            "tackles_won_p90": calc.per90(row["tackles_won"], minutes),
            "dribbled_past_p90": calc.per90(row["dribbled_past"], minutes),
        })
    return rows


def fetch_all(sleep_seconds=3):
    """Fetch every configured stat page. Returns {category: DataFrame | None}.
    One failing page never stops the others (spec: error handling)."""
    results = {}
    for category, cfg in STAT_PAGES.items():
        results[category] = fetch_table(cfg["url"], cfg["table_id"])
        time.sleep(sleep_seconds)
    return results
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python tests/test_scraper.py`
Expected: `all tests: OK`

- [ ] **Step 6: Commit**

```bash
git add scraper/fbref.py tests/fixtures/fbref_passing_sample.html tests/test_scraper.py
git commit -m "feat: FBref scraper and parser with isolated column mapping"
```

---

### Task 5: Scraper orchestration (`scraper/run.py`)

**Files:**
- Create: `scraper/run.py`

**Interfaces:**
- Consumes: `fpl_api.fetch_bootstrap`, `fpl_api.sync_players` (Task 3); `fbref.fetch_all`, `fbref.parse_passing_table`, `fbref.parse_defense_table` (Task 4); `db.get_connection`, `db.init_db`, `db.upsert_player`, `db.upsert_player_stats`, `db.log_scrape` (Task 1)
- Produces: `run.main() -> None` (entrypoint; `python -m scraper.run`)

- [ ] **Step 1: Write `scraper/run.py`**

```python
# scraper/run.py
"""Entrypoint: python -m scraper.run — fetches FPL + FBref, upserts into SQLite.
Run on-demand (weekly, per gameweek). Never crashes the whole run on one bad source."""
import db
from scraper import fpl_api, fbref


def main():
    conn = db.get_connection()
    db.init_db(conn)

    try:
        bootstrap = fpl_api.fetch_bootstrap()
        count = fpl_api.sync_players(conn, bootstrap)
        db.log_scrape(conn, "fpl_api", "ok", detail=f"synced {count} players")
    except Exception as exc:
        db.log_scrape(conn, "fpl_api", "failed", detail=str(exc))
        conn.close()
        return  # no players in DB yet, nothing else to do

    fbref_tables = fbref.fetch_all()

    by_fbref_id = {}
    if fbref_tables.get("passing") is not None:
        for row in fbref.parse_passing_table(fbref_tables["passing"]):
            by_fbref_id.setdefault(row["fbref_id"], {}).update(row)
        db.log_scrape(conn, "fbref_passing", "ok")
    else:
        db.log_scrape(conn, "fbref_passing", "failed", detail="table fetch/parse failed")

    if fbref_tables.get("defense") is not None:
        for row in fbref.parse_defense_table(fbref_tables["defense"]):
            by_fbref_id.setdefault(row["fbref_id"], {}).update(row)
        db.log_scrape(conn, "fbref_defense", "ok")
    else:
        db.log_scrape(conn, "fbref_defense", "failed", detail="table fetch/parse failed")

    players_by_fbref_id = {
        p.get("fbref_id"): p for p in db.list_players(conn) if p.get("fbref_id")
    }
    unmapped = 0
    for fbref_id, stats in by_fbref_id.items():
        player = players_by_fbref_id.get(fbref_id)
        if not player:
            unmapped += 1
            continue
        stats.pop("fbref_id", None)
        db.upsert_player_stats(conn, player["id"], gameweek=current_gameweek(bootstrap), **stats)

    if unmapped:
        db.log_scrape(conn, "fbref_mapping", "partial", detail=f"{unmapped} unmapped fbref_ids")

    conn.close()


def current_gameweek(bootstrap_data):
    for event in bootstrap_data["events"]:
        if event["is_current"]:
            return event["id"]
    return bootstrap_data["events"][0]["id"]


if __name__ == "__main__":
    main()
```

Note: this task assumes the `players.fbref_id` mapping already exists (spec: "mapping built once at season start"). That one-time mapping step (matching FBref IDs to FPL IDs by name+club) is a manual/semi-automatic setup task run once, not part of this weekly scraper — out of scope for this plan's automated code and tracked as a follow-up (see Known Limitations below).

- [ ] **Step 2: Manual smoke check** (network + DB integration — outside `test_scraper.py`'s scope per spec)

Run: `python -m scraper.run`
Expected: no unhandled exception; `data/fpl.db` created/updated; check `scrape_log` shows at least the `fpl_api` row:
```bash
python -c "
import db
conn = db.get_connection()
for row in conn.execute('SELECT * FROM scrape_log ORDER BY id DESC LIMIT 5'):
    print(dict(row))
"
```

- [ ] **Step 3: Commit**

```bash
git add scraper/run.py
git commit -m "feat: scraper orchestration entrypoint with per-source error handling"
```

---

### Task 6: FastAPI app, templates, and fixture matchup view

**Files:**
- Create: `matchup.py`
- Create: `app.py`
- Create: `templates/base.html`
- Create: `templates/players.html`
- Create: `templates/player_detail.html`
- Create: `templates/compare.html`

**Interfaces:**
- Consumes: `db.list_players`, `db.get_player`, `db.get_player_stats` (Task 1); `calc.rolling_avg`, `calc.mirror_positions` (Task 2); `fpl_api.fetch_fixtures`, `fpl_api.get_next_fixture_for_team` (Task 3)
- Produces: `matchup.get_matchup(conn, player, fixtures) -> dict` — shape:
  ```python
  {
      "next_fixture": {"opponent_club": str, "gameweek": int} | None,
      "opponent_candidates": [
          {"name": str, "detailed_position": str,
           "tackles_won_p90_avg5": float | None,
           "dribbled_past_p90_avg5": float | None,
           "aerial_duels_won_pct_avg5": float | None}
      ],
      "fallback": bool,  # True if no mirrored position matched
  }
  ```
- Produces: FastAPI app object `app.app`, routes `GET /`, `GET /player/{player_id}`, `GET /compare`

- [ ] **Step 1: Write `matchup.py`**

```python
# matchup.py
"""Assembles the fixture matchup view: attacker's own stats next to the rolling
5-game defensive stats of opponent players in the mirrored position. No score,
no ranking — see spec Non-goals."""
import db
import calc


def get_matchup(conn, player, fixtures, fpl_api_module):
    team_id = player.get("fpl_team_id")  # resolved by caller; see app.py wiring
    next_fixture = fpl_api_module.get_next_fixture_for_team(fixtures, team_id) if team_id else None
    if not next_fixture:
        return {"next_fixture": None, "opponent_candidates": [], "fallback": False}

    opponent_team_name = (
        next_fixture["opponent_name"]  # filled in by app.py before calling this
    )

    mirrors = calc.mirror_positions(player["position"]) or calc.mirror_positions(
        player.get("detailed_position")
    )

    candidates = [
        p for p in db.list_players(conn)
        if p["club"] == opponent_team_name
        and (mirrors is None or p.get("detailed_position") in mirrors)
    ]
    fallback = False
    if not candidates:
        fallback = True
        candidates = [
            p for p in db.list_players(conn)
            if p["club"] == opponent_team_name and p["position"] in ("DEF", "MID")
        ]

    result = []
    for opp in candidates:
        stats_rows = db.get_player_stats(conn, opp["id"], limit=5)
        result.append({
            "name": opp["name"],
            "detailed_position": opp.get("detailed_position"),
            "tackles_won_p90_avg5": calc.rolling_avg([r["tackles_won_p90"] for r in stats_rows]),
            "dribbled_past_p90_avg5": calc.rolling_avg([r["dribbled_past_p90"] for r in stats_rows]),
            "aerial_duels_won_pct_avg5": calc.rolling_avg([r["aerial_duels_won_pct"] for r in stats_rows]),
        })

    return {
        "next_fixture": {"opponent_club": opponent_team_name, "gameweek": next_fixture["event"]},
        "opponent_candidates": result,
        "fallback": fallback,
    }
```

- [ ] **Step 2: Write `templates/base.html`**

```html
<!DOCTYPE html>
<html>
<head><title>{% block title %}FPL Stats{% endblock %}</title></head>
<body>
  <nav><a href="/">Players</a></nav>
  {% block content %}{% endblock %}
</body>
</html>
```

- [ ] **Step 3: Write `templates/players.html`**

```html
{% extends "base.html" %}
{% block content %}
<form method="get">
  <input name="q" value="{{ q or '' }}" placeholder="search name">
  <select name="position">
    <option value="">All</option>
    {% for pos in ["GKP", "DEF", "MID", "FWD"] %}
      <option value="{{ pos }}" {% if pos == position %}selected{% endif %}>{{ pos }}</option>
    {% endfor %}
  </select>
  <button type="submit">Filter</button>
</form>
<table>
  <tr><th>Name</th><th>Club</th><th>Position</th><th>Price</th><th>Points</th></tr>
  {% for p in players %}
  <tr>
    <td><a href="/player/{{ p.id }}">{{ p.name }}</a></td>
    <td>{{ p.club }}</td><td>{{ p.position }}</td><td>{{ p.price }}</td><td>{{ p.total_points }}</td>
  </tr>
  {% endfor %}
</table>
{% endblock %}
```

- [ ] **Step 4: Write `templates/player_detail.html`**

```html
{% extends "base.html" %}
{% block content %}
<h1>{{ player.name }} ({{ player.club }}, {{ player.position }})</h1>
<table>
  <tr><th>Gameweek</th><th>Minutes</th><th>Key Passes/90</th><th>Prog Passes/90</th><th>Tackles Won/90</th></tr>
  {% for s in stats %}
  <tr>
    <td>{{ s.gameweek }}</td><td>{{ s.minutes }}</td><td>{{ s.key_passes_p90 }}</td>
    <td>{{ s.progressive_passes_p90 }}</td><td>{{ s.tackles_won_p90 }}</td>
  </tr>
  {% endfor %}
</table>

<h2>Next fixture matchup</h2>
{% if matchup.next_fixture %}
  <p>vs {{ matchup.next_fixture.opponent_club }} (GW{{ matchup.next_fixture.gameweek }})</p>
  {% if matchup.fallback %}<p><em>No clear mirror position found — showing all opponent DEF/MID.</em></p>{% endif %}
  <table>
    <tr><th>Opponent</th><th>Position</th><th>Tackles Won% (5-gw avg)</th><th>Dribbled Past/90 (5-gw avg)</th></tr>
    {% for c in matchup.opponent_candidates %}
    <tr>
      <td>{{ c.name }}</td><td>{{ c.detailed_position }}</td>
      <td>{{ c.tackles_won_p90_avg5 }}</td><td>{{ c.dribbled_past_p90_avg5 }}</td>
    </tr>
    {% endfor %}
  </table>
{% else %}
  <p>No upcoming fixture found.</p>
{% endif %}
{% endblock %}
```

- [ ] **Step 5: Write `templates/compare.html`**

```html
{% extends "base.html" %}
{% block content %}
<div style="display:flex; gap:2em;">
  {% for entry in players %}
  <div>
    <h2>{{ entry.player.name }}</h2>
    <p>{{ entry.player.club }} — {{ entry.player.position }}</p>
    {% for s in entry.stats[:1] %}
      <p>Key Passes/90: {{ s.key_passes_p90 }}</p>
      <p>Prog Passes/90: {{ s.progressive_passes_p90 }}</p>
    {% endfor %}
  </div>
  {% endfor %}
</div>
{% endblock %}
```

- [ ] **Step 6: Write `app.py`**

```python
# app.py
"""FastAPI app. Only reads from SQLite — never calls FBref/FPL API directly (spec: architecture)."""
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

import db
import matchup as matchup_module
from scraper import fpl_api

app = FastAPI()
templates = Jinja2Templates(directory="templates")


def get_conn():
    return db.get_connection()


@app.get("/", response_class=HTMLResponse)
def list_players(request: Request, position: str = "", q: str = ""):
    conn = get_conn()
    players = db.list_players(conn, position=position or None, search=q or None)
    conn.close()
    return templates.TemplateResponse(
        "players.html", {"request": request, "players": players, "position": position, "q": q}
    )


def _build_matchup(conn, player):
    """Resolve opponent club name via the FPL fixtures endpoint, then delegate to matchup.py."""
    try:
        fixtures = fpl_api.fetch_fixtures()
    except Exception:
        return {"next_fixture": None, "opponent_candidates": [], "fallback": False}

    bootstrap_teams = {}  # club name lookup not needed here; fixtures carry team IDs only
    # NOTE: resolving team_id -> club name and attaching it to the fixture dict as
    # "opponent_name"/"event" is required before calling matchup.get_matchup; wire this
    # against a cached bootstrap-static team list rather than re-fetching bootstrap
    # per request. Left as a follow-up — see Known Limitations in the plan.
    return {"next_fixture": None, "opponent_candidates": [], "fallback": False}


@app.get("/player/{player_id}", response_class=HTMLResponse)
def player_detail(request: Request, player_id: int):
    conn = get_conn()
    player = db.get_player(conn, player_id)
    stats = db.get_player_stats(conn, player_id)
    matchup = _build_matchup(conn, player)
    conn.close()
    return templates.TemplateResponse(
        "player_detail.html",
        {"request": request, "player": player, "stats": stats, "matchup": matchup},
    )


@app.get("/compare", response_class=HTMLResponse)
def compare(request: Request, ids: str = ""):
    conn = get_conn()
    player_ids = [int(i) for i in ids.split(",") if i.strip().isdigit()][:3]
    entries = []
    for pid in player_ids:
        player = db.get_player(conn, pid)
        if player:
            entries.append({"player": player, "stats": db.get_player_stats(conn, pid)})
    conn.close()
    return templates.TemplateResponse("compare.html", {"request": request, "players": entries})
```

- [ ] **Step 7: Manual verification**

Run:
```bash
uvicorn app:app --reload
```
Visit `http://127.0.0.1:8000/` — expect the player list to render (empty table is fine if the scraper hasn't run yet). Visit `/player/1` and `/compare?ids=1,2` and confirm no server error.

- [ ] **Step 8: Commit**

```bash
git add matchup.py app.py templates/
git commit -m "feat: FastAPI app with player list, detail, compare, and matchup view"
```

---

## Known Limitations (carried forward, not blocking this plan)

- **FBref ↔ FPL player ID mapping** is assumed to already be populated in `players.fbref_id`. The spec calls this a one-time, season-start, semi-manual step (match by name+club) — it is not automated by this plan. Needed before Task 5's scraper run will actually attach any FBref stats to a player.
- **`app.py`'s `_build_matchup`** stubs out the opponent-club-name resolution (fixtures give team IDs, not names) — wiring this against a cached `bootstrap-static` team list is a small follow-up task before the matchup section shows real data end-to-end.
- **FBref table/column names are assumed**, not verified against the live site (no working web access at plan-writing time) — Task 4 isolates them into `STAT_PAGES`/`*_COLUMNS` constants specifically so this is a one-place fix during the first real scrape run, not a rewrite.
- Only `passing` and `defense` FBref pages are wired up (covers key passes, progressive passes, tackles won, dribbled past). `progressive_carries_p90` (possession table) and `xG`/`xA`/`aerial_duels_won_pct` (misc/standard tables) follow the same `fetch_table`/`parse_*` pattern established in Task 4 — add them the same way when needed, not before (YAGNI: get the core loop working end-to-end first).
