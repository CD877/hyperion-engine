"""Integration tests: MockTransport Steam API + real Postgres.

Each test uses a real DB session but rolls back after (see conftest.py).
Steam HTTP calls are intercepted by httpx.MockTransport — no network needed.
"""

from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.ingestion.client import SteamApiClient
from hyperion.ingestion.store import write_ingestion
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_summary import PlayerSummary
from hyperion.models.playtime_snapshot import PlaytimeSnapshot

STEAM_ID = 76561197960287930
SNAPSHOT_AT = datetime(2026, 4, 18, 12, 0, 0, tzinfo=UTC)

# ---------------------------------------------------------------------------
# Canonical fake Steam API responses
# ---------------------------------------------------------------------------

OWNED_PAYLOAD = {
    "response": {
        "game_count": 2,
        "games": [
            {
                "appid": 440,
                "playtime_forever": 300,
                "playtime_windows_forever": 300,
                "playtime_mac_forever": 0,
                "playtime_linux_forever": 0,
                "playtime_deck_forever": 0,
                "rtime_last_played": 1700000000,
            },
            {
                "appid": 730,
                "playtime_forever": 150,
                "playtime_windows_forever": 150,
                "playtime_mac_forever": 0,
                "playtime_linux_forever": 0,
                "playtime_deck_forever": 0,
                "rtime_last_played": 0,
            },
        ],
    }
}

RECENT_PAYLOAD = {"response": {"total_count": 1, "games": [{"appid": 440, "playtime_2weeks": 60}]}}

SUMMARY_PAYLOAD = {
    "response": {
        "players": [
            {
                "steamid": str(STEAM_ID),
                "personaname": "Dennie",
                "avatarfull": "https://example.com/avatar.jpg",
                "profileurl": "https://steamcommunity.com/id/dennie/",
            }
        ]
    }
}


def make_transport(responses: dict[str, object]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        for path_fragment, payload in responses.items():
            if path_fragment in str(request.url):
                return httpx.Response(200, json=payload)
        return httpx.Response(404, json={})

    return httpx.MockTransport(handler)


def all_ok_transport() -> httpx.MockTransport:
    return make_transport(
        {
            "GetOwnedGames": OWNED_PAYLOAD,
            "GetRecentlyPlayedGames": RECENT_PAYLOAD,
            "GetPlayerSummaries": SUMMARY_PAYLOAD,
        }
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _run_write(session: AsyncSession, snapshot_at: datetime = SNAPSHOT_AT) -> None:
    from hyperion.ingestion.parsers import (
        parse_owned_games,
        parse_player_summary,
        parse_recently_played,
    )

    owned = parse_owned_games(OWNED_PAYLOAD, STEAM_ID)
    recent = parse_recently_played(RECENT_PAYLOAD)
    summary = parse_player_summary(SUMMARY_PAYLOAD, STEAM_ID)
    async with session.begin():
        await write_ingestion(session, snapshot_at, owned, recent, summary)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_happy_path_db_rows(db_session: AsyncSession):
    await _run_write(db_session)

    ps = await db_session.get(PlayerSummary, STEAM_ID)
    assert ps is not None
    assert ps.persona_name == "Dennie"

    og_440 = await db_session.get(OwnedGame, (STEAM_ID, 440))
    assert og_440 is not None
    assert og_440.playtime_forever == 300
    assert og_440.playtime_2weeks == 60  # merged from recent

    og_730 = await db_session.get(OwnedGame, (STEAM_ID, 730))
    assert og_730 is not None
    assert og_730.playtime_2weeks == 0  # validated complete recent response establishes zero

    snaps = (
        (
            await db_session.execute(
                select(PlaytimeSnapshot).where(PlaytimeSnapshot.steam_id == STEAM_ID)
            )
        )
        .scalars()
        .all()
    )
    assert len(snaps) == 2


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_idempotent_rerun(db_session: AsyncSession):
    await _run_write(db_session)
    later = datetime(2026, 4, 19, 12, 0, 0, tzinfo=UTC)
    await _run_write(db_session, snapshot_at=later)

    # owned_games still has 2 rows (no duplicates)
    owned = (
        (await db_session.execute(select(OwnedGame).where(OwnedGame.steam_id == STEAM_ID)))
        .scalars()
        .all()
    )
    assert len(owned) == 2

    # snapshots has 4 rows (2 games × 2 snapshot timestamps)
    snaps = (
        (
            await db_session.execute(
                select(PlaytimeSnapshot).where(PlaytimeSnapshot.steam_id == STEAM_ID)
            )
        )
        .scalars()
        .all()
    )
    assert len(snaps) == 4


@pytest.mark.asyncio
async def test_same_snapshot_at_is_noop(db_session: AsyncSession):
    await _run_write(db_session)
    await _run_write(db_session, snapshot_at=SNAPSHOT_AT)  # same timestamp

    snaps = (
        (
            await db_session.execute(
                select(PlaytimeSnapshot).where(PlaytimeSnapshot.steam_id == STEAM_ID)
            )
        )
        .scalars()
        .all()
    )
    assert len(snaps) == 2  # still just 2 — unique constraint + on_conflict_do_nothing


# ---------------------------------------------------------------------------
# Retry on transient Steam failure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retry_on_transient_5xx(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STEAM_API_KEY", "testkey")
    monkeypatch.setenv("STEAM_ID", str(STEAM_ID))
    from hyperion.config import get_settings

    get_settings.cache_clear()

    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if "GetOwnedGames" in str(request.url) and call_count == 1:
            return httpx.Response(503)
        return make_transport(
            {
                "GetOwnedGames": OWNED_PAYLOAD,
                "GetRecentlyPlayedGames": RECENT_PAYLOAD,
                "GetPlayerSummaries": SUMMARY_PAYLOAD,
            }
        )._handler(request)  # type: ignore[attr-defined]

    # Simpler: just verify the client retries (already covered in log masking test).
    # Here we test that a single 503 on GetOwnedGames doesn't abort the run.
    client = SteamApiClient()
    attempt = 0

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempt
        attempt += 1
        if "GetOwnedGames" in str(request.url) and attempt == 1:
            return httpx.Response(503)
        if "GetOwnedGames" in str(request.url):
            return httpx.Response(200, json=OWNED_PAYLOAD)
        if "GetRecentlyPlayedGames" in str(request.url):
            return httpx.Response(200, json=RECENT_PAYLOAD)
        if "GetPlayerSummaries" in str(request.url):
            return httpx.Response(200, json=SUMMARY_PAYLOAD)
        return httpx.Response(404, json={})

    async with client as c:
        c._client = httpx.AsyncClient(transport=httpx.MockTransport(flaky_handler))
        owned = await c.get_owned_games(STEAM_ID)
    assert len(owned) == 2
    assert attempt == 2  # failed once, succeeded on retry


# ---------------------------------------------------------------------------
# Permanent failure: no DB writes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_permanent_5xx_raises_no_db_writes(
    monkeypatch: pytest.MonkeyPatch, db_session: AsyncSession
):
    monkeypatch.setenv("STEAM_API_KEY", "testkey")
    monkeypatch.setenv("STEAM_ID", str(STEAM_ID))
    from hyperion.config import get_settings

    get_settings.cache_clear()

    def always_500(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    client = SteamApiClient()
    async with client as c:
        c._client = httpx.AsyncClient(transport=httpx.MockTransport(always_500))
        with pytest.raises(httpx.HTTPStatusError):
            await c.get_owned_games(STEAM_ID)

    count = (
        (await db_session.execute(select(OwnedGame).where(OwnedGame.steam_id == STEAM_ID)))
        .scalars()
        .all()
    )
    assert len(count) == 0


# ---------------------------------------------------------------------------
# Config validation (SR1, SR2)
# ---------------------------------------------------------------------------


def test_missing_steam_api_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STEAM_API_KEY", "")
    monkeypatch.setenv("STEAM_ID", str(STEAM_ID))
    from hyperion.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    assert not s.steam_api_key.get_secret_value()


@pytest.mark.parametrize("bad_id", ["0", "-1", str(2**63), "notanumber"])
def test_invalid_steam_id_rejected(monkeypatch: pytest.MonkeyPatch, bad_id: str):
    monkeypatch.setenv("STEAM_API_KEY", "testkey")
    monkeypatch.setenv("STEAM_ID", bad_id)
    from hyperion.config import get_settings

    get_settings.cache_clear()
    from pydantic import ValidationError

    with pytest.raises((ValidationError, ValueError)):
        get_settings()
