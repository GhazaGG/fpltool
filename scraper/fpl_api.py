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
