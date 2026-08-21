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
