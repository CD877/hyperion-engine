"""Shared Redis request-start admission. An unavailable budget never grants access."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

from redis.exceptions import RedisError

from hyperion import redis_client
from hyperion.ingestion.errors import ProviderUnavailable

PREFIX = "hyperion:steam:v1"


class ProviderBudget:
    def __init__(self, *, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self.sleep = sleep

    async def acquire(self) -> None:
        # NX with expiry is an atomic distributed one-request token bucket.
        # Only a request start consumes admission; transport retries acquire again.
        try:
            redis = redis_client.get_redis()
            while True:
                cooldown = await redis.ttl(f"{PREFIX}:cooldown")
                if cooldown > 0:
                    await self.sleep(min(float(cooldown), 20.0))
                    continue
                if await redis.set(f"{PREFIX}:request-start", str(time.time()), nx=True, px=1000):
                    return
                await self.sleep(0.1)
        except (RedisError, OSError):
            raise ProviderUnavailable("provider_unavailable") from None

    async def cooldown(self, seconds: int) -> None:
        try:
            await redis_client.get_redis().set(
                f"{PREFIX}:cooldown", "1", ex=max(1, min(900, seconds))
            )
        except (RedisError, OSError):
            raise ProviderUnavailable("provider_unavailable") from None
