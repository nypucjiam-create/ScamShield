"""Fixed-window rate limiting backed by Redis, with an in-process fallback (single instance / tests)."""

from __future__ import annotations

import asyncio
import logging
import time

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger("scamshield.ratelimit")


class RateLimiter:
    def __init__(self) -> None:
        self._redis = None
        self._memory: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()
        url = get_settings().redis_url
        if url:
            try:
                import redis.asyncio as aioredis

                self._redis = aioredis.from_url(url, encoding="utf-8", decode_responses=True)
            except Exception:  # pragma: no cover - import/config errors
                log.warning("Redis unavailable, using in-memory rate limiting")

    async def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int, int]:
        """Register a hit. Returns (allowed, remaining, retry_after_seconds)."""
        bucket = int(time.time() // window_seconds)
        full_key = f"rl:{key}:{bucket}"
        retry_after = window_seconds - int(time.time() % window_seconds)
        count: int
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(full_key)
                pipe.expire(full_key, window_seconds + 1)
                count = int((await pipe.execute())[0])
                return count <= limit, max(0, limit - count), retry_after
            except Exception:
                log.warning("Redis error during rate limiting, falling back to memory")
        async with self._lock:
            now = time.time()
            if len(self._memory) > 50_000:
                self._memory = {k: v for k, v in self._memory.items() if v[1] > now}
            c, exp = self._memory.get(full_key, (0, now + window_seconds))
            c += 1
            self._memory[full_key] = (c, exp)
            count = c
        return count <= limit, max(0, limit - count), retry_after

    async def enforce(self, key: str, limit: int, window_seconds: int) -> None:
        allowed, _, retry_after = await self.hit(key, limit, window_seconds)
        if not allowed:
            raise AppError(
                429,
                "rate_limited",
                "Too many requests, please slow down",
                extra={"retry_after": retry_after},
                headers={"Retry-After": str(retry_after)},
            )

    async def ping(self) -> bool | None:
        if self._redis is None:
            return None
        try:
            return bool(await self._redis.ping())
        except Exception:
            return False

    def reset_memory(self) -> None:
        self._memory.clear()


_limiter: RateLimiter | None = None


def get_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter()
    return _limiter
