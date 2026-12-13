from collections import Counter, deque
from collections.abc import Callable
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException


class RateLimiter:
    """A bounded sliding window with optional quotas within its process limit."""

    def __init__(
        self,
        limit: int,
        clock: Callable[[], float] = monotonic,
        *,
        per_user_limit: int | None = None,
    ) -> None:
        self.limit = limit
        self.per_user_limit = per_user_limit
        self.clock = clock
        self.attempts: deque[tuple[float, int | None]] = deque()
        self.per_user_counts: Counter[int] = Counter()
        self.lock = Lock()

    def check(self, user_id: int | None = None) -> None:
        with self.lock:
            now = self.clock()
            while self.attempts and self.attempts[0][0] <= now - 60:
                _, expired_user_id = self.attempts.popleft()
                if expired_user_id is not None:
                    self.per_user_counts[expired_user_id] -= 1
                    if self.per_user_counts[expired_user_id] == 0:
                        del self.per_user_counts[expired_user_id]
            oldest_blocking_attempt = None
            if len(self.attempts) >= self.limit:
                oldest_blocking_attempt = self.attempts[0][0]
            elif (
                self.per_user_limit is not None
                and user_id is not None
                and self.per_user_counts[user_id] >= self.per_user_limit
            ):
                oldest_blocking_attempt = next(
                    timestamp for timestamp, owner in self.attempts if owner == user_id
                )
            if oldest_blocking_attempt is not None:
                raise HTTPException(
                    status_code=429,
                    detail="Request rate limit reached.",
                    headers={"Retry-After": str(ceil(oldest_blocking_attempt + 60 - now))},
                )
            self.attempts.append((now, user_id))
            if user_id is not None:
                self.per_user_counts[user_id] += 1
