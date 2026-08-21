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
