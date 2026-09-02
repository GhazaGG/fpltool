"""Assert-based checks for fpltool's scraping/calc logic. Run directly: python tests/test_scraper.py"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import calc
import pandas as pd
from scraper import fbref
import db
from scraper import fpl_api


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


def test_sync_history_upsert_roundtrip():
    # Deterministic: no network. Drive _upsert_history_rows against an in-memory DB.
    conn = db.get_connection(":memory:")
    db.init_db(conn)
    db.upsert_player(conn, fpl_id=1, fbref_id=None, name="Test Player", club="Test",
                     position="MID", detailed_position=None, price=5.0,
                     ownership_pct=1.0, total_points=10)

    history = [
        {"round": 1, "minutes": 90, "goals_scored": 1, "assists": 0,
         "expected_goals": 0.5, "expected_assists": 0.2, "tackles": 3,
         "was_home": True, "total_points": 8},
        {"round": 2, "minutes": 45, "goals_scored": 0, "assists": 1,
         "expected_goals": 0.1, "expected_assists": 0.4, "tackles": 1,
         "was_home": False, "total_points": 3},
    ]
    written = fpl_api._upsert_history_rows(conn, 1, history)
    assert written == 2

    rows = db.get_fpl_history(conn, 1)
    assert len(rows) == 2
    # most-recent-first ordering
    assert rows[0]["gameweek"] == 2
    assert rows[0]["assists"] == 1
    assert rows[0]["was_home"] == 0  # stored as int
    assert rows[1]["gameweek"] == 1
    assert rows[1]["goals_scored"] == 1
    assert rows[1]["expected_goals"] == 0.5

    # Re-sync same gameweek updates rather than duplicates
    history2 = [{"round": 2, "minutes": 60, "goals_scored": 1, "assists": 2,
                 "expected_goals": 0.9, "expected_assists": 0.8, "tackles": 2,
                 "was_home": True, "total_points": 10}]
    fpl_api._upsert_history_rows(conn, 1, history2)
    rows = db.get_fpl_history(conn, 1)
    assert len(rows) == 2  # still 2 rows, not 3
    gw2 = next(r for r in rows if r["gameweek"] == 2)
    assert gw2["minutes"] == 60
    assert gw2["goals_scored"] == 1
    assert gw2["assists"] == 2
    assert gw2["was_home"] == 1

    conn.close()


if __name__ == "__main__":
    test_per90()
    test_rolling_avg()
    test_mirror_positions()
    test_parse_passing_table()
    test_fetch_table_returns_none_on_failure()
    test_sync_history_upsert_roundtrip()
    print("all tests: OK")
