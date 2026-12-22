"""At most so many new sessions a minute from one address."""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_minute = per_minute  # 0 switches it off
        self._clock = clock
        self._seen: dict[str, deque[float]] = {}

    def wait(self, who: str) -> int:
        """0 when this request may go ahead, otherwise the seconds to wait."""
        if self.per_minute <= 0:
            return 0
        now = self._clock()
        self._seen = {k: v for k, v in self._seen.items() if v and v[-1] > now - 60}
        times = self._seen.setdefault(who, deque())
        while times and times[0] <= now - 60:
            times.popleft()
        if len(times) >= self.per_minute:
            return max(1, math.ceil(times[0] + 60 - now))
        times.append(now)
        return 0
