"""Assert-based checks for fpltool's scraping/calc logic. Run directly: python tests/test_scraper.py"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import calc
import pandas as pd
from scraper import fbref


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


if __name__ == "__main__":
    test_per90()
    test_rolling_avg()
    test_mirror_positions()
    test_parse_passing_table()
    test_fetch_table_returns_none_on_failure()
    print("all tests: OK")
