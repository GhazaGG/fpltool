# app.py
"""FastAPI app. Only reads from SQLite — never calls FBref/FPL API directly (spec: architecture)."""
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

import db
import matchup as matchup_module
from scraper import fpl_api

app = FastAPI()
templates = Jinja2Templates(directory="templates")

_teams_cache = None


def get_conn():
    return db.get_connection()


def _get_teams():
    """Fetch bootstrap once per process and build team id<->name maps.
    Cached to avoid re-fetching bootstrap on every matchup request."""
    global _teams_cache
    if _teams_cache is None:
        teams = fpl_api.fetch_bootstrap()["teams"]
        _teams_cache = {
            "name_to_id": {t["name"]: t["id"] for t in teams},
            "id_to_name": {t["id"]: t["name"] for t in teams},
        }
    return _teams_cache


@app.get("/", response_class=HTMLResponse)
def list_players(request: Request, position: str = "", q: str = ""):
    conn = get_conn()
    players = db.list_players(conn, position=position or None, search=q or None)
    conn.close()
    return templates.TemplateResponse(
        "players.html", {"request": request, "players": players, "position": position, "q": q}
    )


def _build_matchup(conn, player):
    """Resolve next fixture + opponent club name, then delegate to matchup.py."""
    try:
        fixtures = fpl_api.fetch_fixtures()
        teams = _get_teams()
    except Exception:
        return {"next_fixture": None, "opponent_candidates": [], "fallback": False}

    return matchup_module.get_matchup(conn, player, fixtures, teams)


@app.get("/player/{player_id}", response_class=HTMLResponse)
def player_detail(request: Request, player_id: int):
    conn = get_conn()
    player = db.get_player(conn, player_id)
    stats = db.get_player_stats(conn, player_id)
    matchup = _build_matchup(conn, player)
    conn.close()
    return templates.TemplateResponse(
        "player_detail.html",
        {"request": request, "player": player, "stats": stats, "matchup": matchup},
    )


@app.get("/compare", response_class=HTMLResponse)
def compare(request: Request, ids: str = ""):
    conn = get_conn()
    player_ids = [int(i) for i in ids.split(",") if i.strip().isdigit()][:3]
    entries = []
    for pid in player_ids:
        player = db.get_player(conn, pid)
        if player:
            entries.append({"player": player, "stats": db.get_player_stats(conn, pid)})
    conn.close()
    return templates.TemplateResponse("compare.html", {"request": request, "players": entries})
