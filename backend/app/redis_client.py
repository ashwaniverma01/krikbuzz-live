from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from typing import Optional
import redis.asyncio as aioredis

from app.config import get_settings

logger = logging.getLogger("krikbuzz.redis")


class RedisManager:
    """Manages Redis Pub/Sub and sliding-window rate limiting with in-memory fallback."""

    def __init__(self) -> None:
        self.client: Optional[aioredis.Redis] = None
        self.available: bool = False
        self._local_windows: dict[str, deque[float]] = defaultdict(deque)

    async def connect(self) -> None:
        settings = get_settings()
        try:
            self.client = aioredis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=2,
            )
            await self.client.ping()
            self.available = True
            logger.info("Connected to Redis at %s", settings.redis_url)
        except Exception as exc:
            logger.warning("Redis unavailable (%s); falling back to local in-memory mode.", exc)
            self.client = None
            self.available = False

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()
            self.client = None
            self.available = False

    async def publish(self, channel: str, message: str) -> None:
        if self.client is not None and self.available:
            try:
                await self.client.publish(channel, message)
                return
            except Exception as exc:
                logger.warning("Redis publish failed: %s", exc)

    async def check_rate_limit(
        self,
        key: str,
        limit: int = 5,
        window_seconds: int = 10,
    ) -> tuple[bool, int]:
        """
        Sliding-window rate limiter.
        Returns (allowed, retry_after_seconds).
        """
        now = time.time()
        if self.client is not None and self.available:
            try:
                pipe = self.client.pipeline()
                cutoff = now - window_seconds
                pipe.zremrangebyscore(key, 0, cutoff)
                pipe.zcard(key)
                pipe.zadd(key, {f"{now}": now})
                pipe.expire(key, window_seconds + 1)
                results = await pipe.execute()
                current_count = int(results[1])
                if current_count >= limit:
                    # Remove the optimistic add so rejected requests don't consume quota
                    await self.client.zrem(key, f"{now}")
                    oldest = await self.client.zrange(key, 0, 0, withscores=True)
                    retry_after = (
                        max(1, int(window_seconds - (now - oldest[0][1])) + 1)
                        if oldest
                        else window_seconds
                    )
                    return False, retry_after
                return True, 0
            except Exception as exc:
                logger.warning("Redis rate limit failed, using local fallback: %s", exc)

        # In-memory sliding window fallback
        dq = self._local_windows[key]
        cutoff = now - window_seconds
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
            return False, retry_after
        dq.append(now)
        return True, 0


redis_manager = RedisManager()
