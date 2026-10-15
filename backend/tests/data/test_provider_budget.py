import httpx
import pytest
from redis.exceptions import ConnectionError

from hyperion import redis_client
from hyperion.ingestion.client import SteamApiClient, retry_after
from hyperion.ingestion.errors import ProviderUnavailable
from hyperion.sync.budget import ProviderBudget


async def test_redis_unavailable_prevents_any_http_request(monkeypatch):
    class Broken:
        async def ttl(self, key):
            raise ConnectionError("synthetic")

    monkeypatch.setattr(redis_client, "get_redis", lambda: Broken())
    calls = []

    async def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"response": {"games": []}})

    async with SteamApiClient(_transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderUnavailable):
            await client.get_owned_games(101)
    assert calls == []


async def test_public_metadata_cache_shared_across_users_and_empty_results(fake_redis):
    calls = []

    class Budget(ProviderBudget):
        async def acquire(self):
            pass

    async def handler(request):
        calls.append(request.url)
        return httpx.Response(200, json={"achievementpercentages": {"achievements": []}})

    for _ in range(2):
        async with SteamApiClient(
            _transport=httpx.MockTransport(handler), _budget=Budget()
        ) as client:
            assert await client.get_achievement_percentages(700) == []
    assert len(calls) == 1


async def test_shared_budget_and_bounded_cooldown(fake_redis):
    delays = []

    async def sleep(seconds):
        delays.append(seconds)
        await fake_redis.delete("hyperion:steam:v1:request-start")
        await fake_redis.delete("hyperion:steam:v1:cooldown")

    first = ProviderBudget(sleep=sleep)
    second = ProviderBudget(sleep=sleep)
    await first.acquire()
    await second.acquire()
    assert delays == [0.1]
    await first.cooldown(99999)
    assert await fake_redis.ttl("hyperion:steam:v1:cooldown") <= 900
    await second.acquire()
    assert delays[-1] <= 20


def test_retry_after_bounded():
    assert retry_after("99999") == 900
    assert retry_after("-3") == 1
    assert retry_after("garbage") == 30
