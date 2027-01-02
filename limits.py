import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import HTTPException, Request

VISITOR_LIMIT = 10   # questions per visitor per hour
DAILY_LIMIT = 200    # questions per day for the whole app

HOUR = 60 * 60
DAY = 24 * HOUR

_visitors = defaultdict(deque)
_everyone = deque()
_lock = Lock()

def _remove_old(times, now, max_age):
    while times and now - times[0] > max_age:
        times.popleft()

def check_ask_limit(request: Request):
    now = time.time()

    with _lock:
        recent = _visitors[request.client.host]
        _remove_old(recent, now, HOUR)
        _remove_old(_everyone, now, DAY)

        if len(recent) >= VISITOR_LIMIT:
            raise HTTPException(status_code=429, detail="You've reached the hourly question limit. Please try again later.")
        if len(_everyone) >= DAILY_LIMIT:
            raise HTTPException(status_code=429, detail="The assistant has reached its daily limit. Please come back tomorrow.")

        recent.append(now)
        _everyone.append(now)