"""
Custom Redis-based rate limiter — fixed-window counter, no third-party
rate-limit library. For a given (scope, client) pair, each request runs
INCR on a Redis key; the first hit in a window sets a TTL equal to the
window length, so the key self-expires and the count resets naturally.

INCR is atomic in Redis, so concurrent requests can't race past the
limit — every caller sees a unique, correctly-ordered count even under
concurrent load. That atomicity is the whole reason to do this in Redis
instead of an in-process counter.
"""

from fastapi import Request

from app.core.exceptions import AppException
from app.core.redis_client import redis_client


class RateLimitExceededException(AppException):
    status_code = 429
    message = "Rate limit exceeded. Please try again later."


def _client_key(request: Request) -> str:
    client_ip = request.client.host if request.client else "unknown"
    return f"ip:{client_ip}"


class RateLimiter:
    """
    FastAPI dependency. Usage:
        dependencies=[Depends(RateLimiter(times=5, seconds=60))]

    `scope` gives the route its own bucket — defaults to the request
    path, so /auth/login and /documents/upload never share a counter.
    """

    def __init__(self, times: int, seconds: int, scope: str | None = None):
        self.times = times
        self.seconds = seconds
        self.scope = scope

    async def __call__(self, request: Request) -> None:
        scope = self.scope or request.url.path
        key = f"ratelimit:{scope}:{_client_key(request)}"

        current = await redis_client.incr(key)
        if current == 1:
            # First request in this window — start the TTL clock.
            await redis_client.expire(key, self.seconds)

        if current > self.times:
            raise RateLimitExceededException(
                f"Rate limit exceeded: max {self.times} requests per {self.seconds}s"
            )