"""Official FPL API — free, public, stable. Provides price/ownership/points, not advanced stats."""
import time

import requests

BASE_URL = "https://fantasy.premierleague.com/api/"

ELEMENT_TYPE_TO_POSITION = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}

# Per-gameweek stat keys copied from element-summary `history` rows into fpl_history.
# `round`/`opponent_team`/administrative keys are handled (or skipped) separately.
HISTORY_STAT_COLUMNS = [
    "minutes", "goals_scored", "assists", "expected_goals", "expected_assists",
    "expected_goal_involvements", "tackles", "recoveries",
    "clearances_blocks_interceptions", "saves", "clean_sheets", "goals_conceded",
    "ict_index", "threat", "creativity", "influence", "bps", "bonus",
    "yellow_cards", "red_cards", "starts", "total_points", "value", "was_home",
]


def fetch_bootstrap():
    resp = requests.get(BASE_URL + "bootstrap-static/", timeout=15)
    resp.raise_for_status()
    return resp.json()


def fetch_fixtures():
    resp = requests.get(BASE_URL + "fixtures/", timeout=15)
    resp.raise_for_status()
    return resp.json()


def fetch_element_summary(element_id):
    resp = requests.get(BASE_URL + f"element-summary/{element_id}/", timeout=15)
    resp.raise_for_status()
    return resp.json()


def _upsert_history_rows(conn, player_id, history):
    """Upsert one player's gameweek `history` rows into fpl_history. Returns rows written."""
    import db

    for row in history:
        gameweek = row.get("round")
        if gameweek is None:
            continue
        stats = {k: row.get(k) for k in HISTORY_STAT_COLUMNS if k in row}
        db.upsert_fpl_history(conn, player_id, gameweek, **stats)
    return len(history)


def sync_history(conn, players, sleep_seconds=0.1):
    """Fetch element-summary for each player and upsert per-gameweek rows.

    `players` is an iterable of dicts from db.list_players (needs `id` and `fpl_id`).
    Skips a player cleanly on network/parse error. Returns total rows upserted.
    """
    import db

    total = 0
    for player in players:
        try:
            summary = fetch_element_summary(player["fpl_id"])
            total += _upsert_history_rows(conn, player["id"], summary.get("history", []))
        except Exception as exc:
            db.log_scrape(conn, "fpl_history", "partial",
                          detail=f"skip {player['id']}: {exc}")
            continue
        if sleep_seconds:
            time.sleep(sleep_seconds)
    return total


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
