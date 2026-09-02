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
