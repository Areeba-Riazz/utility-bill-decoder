"""
ratelimit.py — Thread-safe token-bucket rate limiter.

Implements ≤ REQUESTS_PER_MINUTE requests across all threads,
shared via a module-level instance.
"""
from __future__ import annotations

import threading
import time


class TokenBucketLimiter:
    """
    Thread-safe token bucket. One token = one request.

    Refills at `rate` tokens per second.
    `capacity` = burst limit (max tokens stored = rate * 60 / rate = capacity).
    """

    def __init__(self, rate_per_minute: int):
        self._rate = rate_per_minute / 60.0  # tokens per second
        self._capacity = rate_per_minute     # max burst = 1 full minute
        self._tokens = float(rate_per_minute)
        self._lock = threading.Lock()
        self._last_refill = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        new_tokens = elapsed * self._rate
        self._tokens = min(self._capacity, self._tokens + new_tokens)
        self._last_refill = now

    def acquire(self, timeout: float = 120.0) -> None:
        """
        Block until a token is available, then consume it.

        Raises TimeoutError if no token is available within `timeout` seconds.
        """
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                # Calculate how long to wait for the next token
                wait = (1.0 - self._tokens) / self._rate
            if time.monotonic() + wait > deadline:
                raise TimeoutError("Rate limiter: timed out waiting for a request token.")
            time.sleep(min(wait, 1.0))
