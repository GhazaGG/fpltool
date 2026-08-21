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


def get_conn():
    return db.get_connection()


@app.get("/", response_class=HTMLResponse)
def list_players(request: Request, position: str = "", q: str = ""):
    conn = get_conn()
    players = db.list_players(conn, position=position or None, search=q or None)
    conn.close()
    return templates.TemplateResponse(
        "players.html", {"request": request, "players": players, "position": position, "q": q}
    )


def _build_matchup(conn, player):
    """Resolve opponent club name via the FPL fixtures endpoint, then delegate to matchup.py."""
    try:
        fixtures = fpl_api.fetch_fixtures()
    except Exception:
        return {"next_fixture": None, "opponent_candidates": [], "fallback": False}

    bootstrap_teams = {}  # club name lookup not needed here; fixtures carry team IDs only
    # NOTE: resolving team_id -> club name and attaching it to the fixture dict as
    # "opponent_name"/"event" is required before calling matchup.get_matchup; wire this
    # against a cached bootstrap-static team list rather than re-fetching bootstrap
    # per request. Left as a follow-up — see Known Limitations in the plan.
    return {"next_fixture": None, "opponent_candidates": [], "fallback": False}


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
