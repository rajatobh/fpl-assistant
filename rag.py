# import chromadb
import anthropic
import os
import re
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
# chroma_client = chromadb.Client()
# collection = chroma_client.create_collection(name="fpl_players")

STATUS_MAP = {
    'a': 'Available',
    'd': 'Doubtful',
    'i': 'Injured',
    's': 'Suspended',
    'u': 'Unavailable'
}

def build_player_doc(player, positions, teams):
    name = f"{player['first_name']} {player['second_name']}"
    position = positions[player['element_type']]
    team = teams[player['team']]
    price = player['now_cost'] / 10
    points = player['total_points']
    value = round(points / price, 1) if price > 0 else 0
    status = STATUS_MAP.get(player['status'], 'Unknown')
    news = player['news'] or 'No injury news'
    
    return f"{name} plays as {position} for {team}. Price: £{price}m. Total points: {points}. Form: {player['form']}. Value: {value} points per £1m. Status: {status}. News: {news}."

def filter_players(question, players, positions, teams, limit=20):
    q = question.lower()
    matches = players

    # Position
    keywords = {
        'GKP': ['keeper', 'gkp'],
        'DEF': ['defender', 'defence'],
        'MID': ['midfield'],
        'FWD': ['forward', 'striker', 'fwd']
    }
    wanted = [pos for pos, words in keywords.items() if any(w in q for w in words)]
    if wanted:
        matches = [p for p in matches if positions[p['element_type']] in wanted]

    # Team
    wanted_teams = [id for id, name in teams.items() if name.lower() in q]
    if wanted_teams:
        matches = [p for p in matches if p['team'] in wanted_teams]

    # Price
    price = re.search(r'(?:under|below|less than)\s*£?(\d+(?:\.\d+)?)', q)
    if price:
        matches = [p for p in matches if p['now_cost'] / 10 <= float(price.group(1))]

    # Availability
    statuses = [s for s, word in {'i': 'injur', 'd': 'doubt', 's': 'suspend'}.items() if word in q]
    if statuses:
        matches = [p for p in matches if p['status'] in statuses]

    # Best players first
    if re.search(r'\b(form|hot)\b', q):
        matches = sorted(matches, key=lambda p: float(p['form']), reverse=True)
    elif any(w in q for w in ['value', 'cheap', 'budget']):
        matches = sorted(matches, key=lambda p: p['total_points'] / p['now_cost'], reverse=True)
    else:
        matches = sorted(matches, key=lambda p: p['total_points'], reverse=True)

    # Always include players mentioned by name
    named = [p for p in players if len(p['web_name']) > 3
             and re.search(rf"\b{re.escape(p['web_name'].lower())}\b", q)]
    others = [p for p in matches if p not in named]

    return (named + others)[:limit]

def build_fixtures_text(fixtures, teams, num_games=5):
    upcoming = {team_id: [] for team_id in teams}

    for f in fixtures:
        if f['event'] is None:  # postponed, no gameweek yet
            continue
        home, away = f['team_h'], f['team_a']
        upcoming[home].append((f['event'], f"{teams[away]} at home", f['team_h_difficulty']))
        upcoming[away].append((f['event'], f"{teams[home]} away", f['team_a_difficulty']))

    rows = []
    for team_id, games in upcoming.items():
        games = sorted(games)[:num_games]
        if not games:
            continue
        average = sum(g[2] for g in games) / len(games)
        details = ", ".join(f"{opponent} (difficulty {difficulty})" for _, opponent, difficulty in games)
        rows.append((average, f"{teams[team_id]}: average {average:.1f} | {details}"))

    rows.sort()
    return "\n".join(text for _, text in rows)

# def load_players_into_chroma(players, positions, teams):
#     documents = [build_player_doc(p, positions, teams) for p in players]
#     ids = [str(p['id']) for p in players]
#     collection.add(documents=documents, ids=ids)
#     print(f"✅ Loaded {len(documents)} players into ChromaDB")

# def query_fpl_assistant(question: str, players=None, positions=None, teams=None, fixtures_text=""):
    # if players and positions and teams:
    #     selected = filter_players(question, players, positions, teams)
    #     context = "\n".join(build_player_doc(p, positions, teams) for p in selected)
    # else:
    #     results = collection.query(query_texts=[question], n_results=20)
    #     context = "\n".join(results['documents'][0])
def query_fpl_assistant(question, players, positions, teams, fixtures_text=""):
    selected = filter_players(question, players, positions, teams)
    context = "\n".join(build_player_doc(p, positions, teams) for p in selected)

    message = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=500,
        thinking={"type": "disabled"},
        messages=[
            {
                "role": "user",
                "content": f"""You are an FPL (Fantasy Premier League) assistant. 
Use the following player data to answer the question.

Player data:
{context}

Next 5 fixtures per team, easiest first (difficulty 1 = easy, 5 = hard).
Each row is from that team's point of view. Only use a team's own row when describing its fixtures:
{fixtures_text}

Question: {question}

Answer in under 150 words, based only on the data provided."""
            }
        ]
    )
    usage = message.usage
    cost = (usage.input_tokens * 0.10 + usage.output_tokens * 0.50) / 1_000_000
    print(f"[{usage.input_tokens} in, {usage.output_tokens} out, ${cost:.4f}]")
        
    return message.content[0].text