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

CREATE TABLE IF NOT EXISTS fpl_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id),
    gameweek INTEGER NOT NULL,
    minutes INTEGER,
    goals_scored INTEGER,
    assists INTEGER,
    expected_goals REAL,
    expected_assists REAL,
    expected_goal_involvements REAL,
    tackles INTEGER,
    recoveries INTEGER,
    clearances_blocks_interceptions INTEGER,
    saves INTEGER,
    clean_sheets INTEGER,
    goals_conceded INTEGER,
    ict_index REAL,
    threat REAL,
    creativity REAL,
    influence REAL,
    bps INTEGER,
    bonus INTEGER,
    yellow_cards INTEGER,
    red_cards INTEGER,
    starts INTEGER,
    total_points INTEGER,
    value INTEGER,
    was_home INTEGER,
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


def upsert_fpl_history(conn, player_id, gameweek, **stats):
    cols = ["player_id", "gameweek"] + list(stats.keys())
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{k}=excluded.{k}" for k in stats.keys())
    values = [player_id, gameweek] + list(stats.values())
    conn.execute(
        f"""
        INSERT INTO fpl_history ({", ".join(cols)})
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


def get_fpl_history(conn, player_id, limit=None):
    query = "SELECT * FROM fpl_history WHERE player_id = ? ORDER BY gameweek DESC"
    if limit:
        query += f" LIMIT {int(limit)}"
    return [dict(r) for r in conn.execute(query, (player_id,)).fetchall()]
