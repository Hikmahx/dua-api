import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request


class RateLimit:
    """
    Allows `limit` requests per `window_seconds` from one IP, or for any other key passed to `check`.
    Past that the API answers 429 rate_limited with a Retry-After header.

    Usage:
        auth_limit = RateLimit(limit=10, window_seconds=60)

        @router.post("/google", dependencies=[Depends(auth_limit)])

    The counters live in this process only, so they reset when the server restarts
    and each server process counts on its own.
    """

    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = Lock()

    def __call__(self, request: Request) -> None:
        self.check(request.client.host if request.client else "unknown")

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:  # drops IPs that have gone quiet
                self._sweep(now)
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = int(self.window - (now - hits[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail="rate_limited",
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)

    def _sweep(self, now: float) -> None:
        quiet = [k for k, h in self._hits.items() if not h or h[-1] <= now - self.window]
        for key in quiet:
            del self._hits[key]
