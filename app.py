import anthropic
import unicodedata
from fastapi import Depends, FastAPI, HTTPException, Query
from limits import check_ask_limit
from api import get_bootstrap_data, get_player_history, get_fixtures
from database import create_tables, add_to_watchlist, get_watchlist, remove_from_watchlist
from pydantic import BaseModel, Field
from rag import query_fpl_assistant, build_fixtures_text
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from typing import Literal

app = FastAPI(title="FPL Assistant API")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Load data on startup
def load_data():
    data = get_bootstrap_data()
    players = data['elements']
    positions = {t['id']: t['singular_name_short'] for t in data['element_types']}
    teams = {t['id']: t['name'] for t in data['teams']}
    return players, positions, teams

def load_upcoming_fixtures(teams, num_games=5):
    short_names = {t['id']: t['short_name'] for t in get_bootstrap_data()['teams']}
    upcoming = {name: [] for name in teams.values()}

    scheduled = [f for f in get_fixtures() if f['event'] is not None]
    scheduled.sort(key=lambda f: (f['event'], f['kickoff_time'] or ""))

    for f in scheduled:
        home, away = f['team_h'], f['team_a']
        upcoming[teams[home]].append({"opponent": short_names[away], "venue": "H", "difficulty": f['team_h_difficulty']})
        upcoming[teams[away]].append({"opponent": short_names[home], "venue": "A", "difficulty": f['team_a_difficulty']})

    return {team: games[:num_games] for team, games in upcoming.items()}

def format_player(player, positions, teams):
    price = player['now_cost'] / 10
    points = player['total_points']
    return {
        "id": player['id'],
        "name": f"{player['first_name']} {player['second_name']}",
        "team": teams[player['team']],
        "position": positions[player['element_type']],
        "price": price,
        "points": points,
        "form": float(player['form']),
        "value": round(points / price, 1) if price > 0 else 0,
        "status": player['status'],
        "news": player['news']
    }

def normalize(text):
    text = text.casefold().translate(str.maketrans({"ø": "o", "ł": "l", "đ": "d"}))
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))

# Setup database
create_tables()

@app.get("/", include_in_schema=False)
def home():
    return FileResponse("static/index.html")

@app.get("/players")
def get_players(
    name: str = None,
    position: str = None,
    max_price: float = None,
    sort_by: str = None,
    order: Literal["asc", "desc"] = "desc",
    watchlist: bool = False,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    players, positions, teams = load_data()
    results = [format_player(p, positions, teams) for p in players]
    saved_ids = {row[1] for row in get_watchlist()}
    if watchlist:
        results = [p for p in results if p['id'] in saved_ids]
    if name:
        results = [p for p in results if normalize(name) in normalize(p['name'])]
    if position:
        results = [p for p in results if p['position'] == position.upper()]
    if max_price is not None:
        results = [p for p in results if p['price'] <= max_price]
    if sort_by in ("points", "price", "value", "form"):
        results.sort(key=lambda p: p[sort_by], reverse=(order == "desc"))

    page = results[offset:offset + limit]
    upcoming = load_upcoming_fixtures(teams)
    for p in page:
        p["fixtures"] = upcoming[p["team"]]
        p["saved"] = p["id"] in saved_ids

    return {
        "total": len(results),
        "limit": limit,
        "offset": offset,
        "players": page
    }

@app.get("/players/top")
def get_top_players(position: str, limit: int = Query(10, ge=1, le=100)):
    players, positions, teams = load_data()
    results = [format_player(p, positions, teams) for p in players]
    results = [p for p in results if p['position'] == position.upper()]
    results.sort(key=lambda p: p['points'], reverse=True)
    return {"position": position.upper(), "players": results[:limit]}

@app.get("/watchlist")
def view_watchlist():
    players = get_watchlist()
    result = []
    for player in players:
        _, player_id, name, team, position, price, points = player
        result.append({
            "player_id": player_id,
            "name": name,
            "team": team,
            "position": position,
            "price": price,
            "points": points
        })
    return {"count": len(result), "players": result}

@app.post("/watchlist/{player_id}")
def add_player_to_watchlist(player_id: int):
    player = get_player(player_id)  # returns a 404 if the player doesn't exist
    add_to_watchlist(player_id, player["name"], player["team"], player["position"], player["price"], player["points"])
    return {"message": f"{player['name']} added to watchlist!"}

@app.delete("/watchlist/{player_id}")
def remove_player_from_watchlist(player_id: int):
    remove_from_watchlist(player_id)
    return {"message": "Player removed from watchlist!"}

@app.get("/players/search")
def search_players(name: str):
    players, positions, teams = load_data()
    results = [format_player(p, positions, teams) for p in players]
    results = [p for p in results if name.lower() in p['name'].lower()]

    if not results:
        raise HTTPException(status_code=404, detail=f"No players found matching '{name}'")

    return {"count": len(results), "players": results}

@app.get("/players/{player_id}")
def get_player(player_id: int):
    players, positions, teams = load_data()
    for player in players:
        if player['id'] == player_id:
            return format_player(player, positions, teams)
    raise HTTPException(status_code=404, detail=f"Player with ID {player_id} not found")

@app.get("/players/{player_id}/history")
def get_history(player_id: int):
    try:
        history = get_player_history(player_id)
    except Exception:
        raise HTTPException(status_code=404, detail=f"Player with ID {player_id} not found")
    
    total_points = sum(gw['total_points'] for gw in history)

    result = []
    for gw in history:
        result.append({
            "gameweek": gw['round'],
            "points": gw['total_points'],
            "price": gw['value'] / 10,
            "goals": gw['goals_scored'],
            "assists": gw['assists']
        })
    
    return {
        "player_id": player_id,
        "total_points": total_points,
        "history": result
    }
class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)

@app.post("/ask", dependencies=[Depends(check_ask_limit)])
def ask_assistant(body: Question):
    players, positions, teams = load_data()
    fixtures_text = build_fixtures_text(get_fixtures(), teams)

    try:
        answer = query_fpl_assistant(body.question, players, positions, teams, fixtures_text)
    except anthropic.APIError:
        raise HTTPException(status_code=502, detail="The AI assistant is unavailable, try again later")

    return {"question": body.question, "answer": answer}