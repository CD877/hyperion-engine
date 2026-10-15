"""SR5: API key must never appear in log output across all client paths."""

import logging

import httpx
import pytest

from hyperion.ingestion.client import SteamApiClient
from hyperion.ingestion.errors import ProviderBlocked

STEAM_ID = 76561197960287930
FAKE_KEY = "SUPERSECRETKEY_MUSTNOTLEAK"


def _make_client(
    monkeypatch: pytest.MonkeyPatch, transport: httpx.AsyncBaseTransport
) -> SteamApiClient:
    monkeypatch.setenv("STEAM_API_KEY", FAKE_KEY)
    monkeypatch.setenv("STEAM_ID", str(STEAM_ID))
    from hyperion.config import get_settings

    get_settings.cache_clear()
    return SteamApiClient(_transport=transport)


def _assert_key_not_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    for record in caplog.records:
        assert FAKE_KEY not in record.getMessage(), (
            f"API key leaked in log record: {record.getMessage()!r}"
        )
        if record.exc_text:
            assert FAKE_KEY not in record.exc_text


@pytest.mark.asyncio
async def test_key_masked_on_happy_path(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    payload = {"response": {"game_count": 0, "games": []}}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    client = _make_client(monkeypatch, httpx.MockTransport(handler))
    async with client as c:
        with caplog.at_level(logging.DEBUG, logger="hyperion.ingestion.client"):
            await c.get_owned_games(STEAM_ID)

    _assert_key_not_in_logs(caplog)


@pytest.mark.asyncio
async def test_key_masked_on_5xx(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(500)

    client = _make_client(monkeypatch, httpx.MockTransport(handler))
    async with client as c:
        with caplog.at_level(logging.DEBUG, logger="hyperion.ingestion.client"):
            with pytest.raises(httpx.HTTPStatusError):
                await c.get_owned_games(STEAM_ID)

    assert call_count == 3  # retried 3 times
    _assert_key_not_in_logs(caplog)


@pytest.mark.asyncio
async def test_key_masked_on_4xx(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    client = _make_client(monkeypatch, httpx.MockTransport(handler))
    async with client as c:
        with caplog.at_level(logging.DEBUG, logger="hyperion.ingestion.client"):
            with pytest.raises(ProviderBlocked):
                await c.get_owned_games(STEAM_ID)

    _assert_key_not_in_logs(caplog)


@pytest.mark.asyncio
async def test_key_masked_on_transport_error(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = _make_client(monkeypatch, httpx.MockTransport(handler))
    async with client as c:
        with caplog.at_level(logging.DEBUG, logger="hyperion.ingestion.client"):
            with pytest.raises(httpx.ConnectError):
                await c.get_owned_games(STEAM_ID)

    _assert_key_not_in_logs(caplog)
