# matchup.py
"""Assembles the fixture matchup view: attacker's own stats next to the rolling
5-game defensive stats of opponent players in the mirrored position. No score,
no ranking — see spec Non-goals."""
import db
import calc
from scraper import fpl_api


def get_matchup(conn, player, fixtures, teams):
    team_id = teams["name_to_id"].get(player["club"])
    next_fixture = fpl_api.get_next_fixture_for_team(fixtures, team_id) if team_id else None
    if not next_fixture:
        return {"next_fixture": None, "opponent_candidates": [], "fallback": False}

    opp_team_id = (
        next_fixture["team_h"] if next_fixture["team_a"] == team_id else next_fixture["team_a"]
    )
    opponent_team_name = teams["id_to_name"].get(opp_team_id)

    mirrors = calc.mirror_positions(player["position"]) or calc.mirror_positions(
        player.get("detailed_position")
    )

    candidates = []
    if mirrors:
        candidates = [
            p for p in db.list_players(conn)
            if p["club"] == opponent_team_name
            and p.get("detailed_position") in mirrors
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
