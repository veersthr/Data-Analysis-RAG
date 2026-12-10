"""Per-user question limits, so one user can't use up the shared Groq quota.

Counts are kept in memory: they reset when the backend restarts and are not shared between
processes. That fits the single-process free-tier deployment; use a shared store (e.g. Redis)
if the backend is ever scaled out.
"""
import math
import threading
import time
from collections import defaultdict, deque

MINUTE = 60
DAY = 24 * 60 * 60


class RateLimitExceeded(Exception):
    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.retry_after = retry_after


class RateLimiter:
    def __init__(self, per_minute: int, per_day: int, clock=time.monotonic):
        self.per_minute = per_minute
        self.per_day = per_day
        self._clock = clock
        self._lock = threading.Lock()  # /ask runs in a thread pool
        self._times: dict[str, deque[float]] = defaultdict(deque)

    def check(self, user_id: str) -> None:
        """Record one question for user_id, or raise RateLimitExceeded if over a limit."""
        with self._lock:
            now = self._clock()
            times = self._times[user_id]
            while times and now - times[0] >= DAY:
                times.popleft()

            if len(times) >= self.per_day:
                wait = math.ceil(DAY - (now - times[0]))
                raise RateLimitExceeded(
                    f"You've reached the limit of {self.per_day} questions per day. "
                    f"Please try again in about {math.ceil(wait / 3600)} hour(s).", wait)

            recent = [t for t in times if now - t < MINUTE]
            if len(recent) >= self.per_minute:
                wait = math.ceil(MINUTE - (now - recent[0]))
                raise RateLimitExceeded(
                    f"You're asking questions too quickly. Please try again in {wait} seconds.", wait)

            times.append(now)
