import time
import requests

BASE_URL = "https://fantasy.premierleague.com/api"
CACHE_SECONDS = 600  # 10 minutes

_cache = {}

def fetch_json(url):
    cached = _cache.get(url)
    if cached and time.time() - cached["time"] < CACHE_SECONDS:
        return cached["data"]

    print(f"Fetching {url}")
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    data = response.json()
    _cache[url] = {"time": time.time(), "data": data}
    return data

def get_bootstrap_data():
    return fetch_json(f"{BASE_URL}/bootstrap-static/")

def get_player_history(player_id):
    return fetch_json(f"{BASE_URL}/element-summary/{player_id}/")['history']

def get_fixtures():
    return fetch_json(f"{BASE_URL}/fixtures/?future=1")