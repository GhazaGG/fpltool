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

    try:
        players = db.list_players(conn)
        rows = fpl_api.sync_history(conn, players)
        db.log_scrape(conn, "fpl_history", "ok", detail=f"upserted {rows} gameweek rows")
    except Exception as exc:
        db.log_scrape(conn, "fpl_history", "failed", detail=str(exc))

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
