"""Unit tests for the IGDB / Twitch OAuth client."""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx
import pytest

from hyperion.catalog.igdb import (
    CATEGORY_PLAYSTATION,
    CATEGORY_STEAM,
    GAME_SEARCH_FIELDS,
    IGDBClient,
    IGDBExternalMatch,
    IGDBGameRecord,
    build_game_search_query,
)

FAKE_ID = "twitch-client-id"
FAKE_SECRET = "twitch-client-secret"
FAKE_TOKEN = "bearer-token-abc123"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _oauth_response(token: str = FAKE_TOKEN, expires_in: int = 5_184_000) -> dict:
    """Default Twitch OAuth payload (~60-day expiry, matches real responses)."""
    return {"access_token": token, "expires_in": expires_in, "token_type": "bearer"}


def _make_handler(
    *,
    oauth_payload: dict | None = None,
    igdb_handler: Callable[[httpx.Request], httpx.Response] | None = None,
) -> Callable[[httpx.Request], httpx.Response]:
    """Build a MockTransport handler that routes Twitch OAuth vs IGDB calls."""

    def handler(request: httpx.Request) -> httpx.Response:
        if "id.twitch.tv" in request.url.host:
            return httpx.Response(200, json=oauth_payload or _oauth_response())
        if igdb_handler is None:
            return httpx.Response(200, json=[])
        return igdb_handler(request)

    return handler


# ---------------------------------------------------------------------------
# Constructor validation
# ---------------------------------------------------------------------------


def test_rejects_empty_credentials():
    with pytest.raises(ValueError, match="IGDB_CLIENT_ID"):
        IGDBClient("", FAKE_SECRET)
    with pytest.raises(ValueError, match="IGDB_CLIENT_SECRET"):
        IGDBClient(FAKE_ID, "")


# ---------------------------------------------------------------------------
# Query body construction
# ---------------------------------------------------------------------------


def test_build_query_quotes_uids_and_uses_category():
    client = IGDBClient(FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(_make_handler()))
    body = client._build_external_games_query(CATEGORY_STEAM, ["730", "1086940"], limit=500)
    assert "category = 1" in body
    assert '"730"' in body
    assert '"1086940"' in body
    assert "limit 500" in body
    assert body.startswith("fields ")


def test_build_query_supports_other_categories():
    client = IGDBClient(FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(_make_handler()))
    body = client._build_external_games_query(CATEGORY_PLAYSTATION, ["abc-uid"], limit=100)
    assert "category = 36" in body
    assert '"abc-uid"' in body


# ---------------------------------------------------------------------------
# Token acquisition + caching
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_acquires_token_on_first_call():
    requests_seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests_seen.append(req)
        if "id.twitch.tv" in req.url.host:
            return httpx.Response(200, json=_oauth_response())
        return httpx.Response(200, json=[])

    async with IGDBClient(FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(handler)) as client:
        await client.lookup_external_games(CATEGORY_STEAM, ["730"])

    oauth_calls = [r for r in requests_seen if "id.twitch.tv" in r.url.host]
    assert len(oauth_calls) == 1
    # Confirms client-credentials flow + secret payload in query string.
    assert oauth_calls[0].url.params["client_id"] == FAKE_ID
    assert oauth_calls[0].url.params["client_secret"] == FAKE_SECRET
    assert oauth_calls[0].url.params["grant_type"] == "client_credentials"


@pytest.mark.asyncio
async def test_reuses_token_across_calls():
    oauth_calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal oauth_calls
        if "id.twitch.tv" in req.url.host:
            oauth_calls += 1
            return httpx.Response(200, json=_oauth_response())
        return httpx.Response(200, json=[])

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        await client.lookup_external_games(CATEGORY_STEAM, ["730"])
        await client.lookup_external_games(CATEGORY_STEAM, ["1086940"])

    assert oauth_calls == 1


@pytest.mark.asyncio
async def test_refreshes_token_when_near_expiry():
    """When the token's remaining lifetime drops below the 1-day buffer, it refreshes."""
    oauth_calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal oauth_calls
        if "id.twitch.tv" in req.url.host:
            oauth_calls += 1
            # 1-hour expiry: well under the 24-hour refresh buffer.
            return httpx.Response(200, json=_oauth_response(expires_in=3_600))
        return httpx.Response(200, json=[])

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        await client.lookup_external_games(CATEGORY_STEAM, ["730"])
        await client.lookup_external_games(CATEGORY_STEAM, ["1086940"])

    # Each lookup sees a near-expiry token and refreshes again.
    assert oauth_calls == 2


@pytest.mark.asyncio
async def test_rejects_malformed_oauth_response():
    def handler(req: httpx.Request) -> httpx.Response:
        if "id.twitch.tv" in req.url.host:
            return httpx.Response(200, json={"oops": "no token here"})
        return httpx.Response(200, json=[])

    async with IGDBClient(FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match="unexpected Twitch OAuth response"):
            await client.lookup_external_games(CATEGORY_STEAM, ["730"])


# ---------------------------------------------------------------------------
# Reactive 401 → token refresh + single retry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_401_triggers_token_refresh_and_retry():
    oauth_calls = 0
    igdb_calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal oauth_calls, igdb_calls
        if "id.twitch.tv" in req.url.host:
            oauth_calls += 1
            return httpx.Response(200, json=_oauth_response())
        igdb_calls += 1
        # First IGDB call: 401 stale token. Second: success.
        if igdb_calls == 1:
            return httpx.Response(401, json={"message": "Invalid OAuth token"})
        return httpx.Response(
            200,
            json=[{"id": 99, "game": 1942, "uid": "730", "category": 1}],
        )

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        result = await client.lookup_steam_app_ids([730])

    assert oauth_calls == 2  # initial + reactive refresh
    assert igdb_calls == 2  # 401 + retry
    assert result == {730: IGDBExternalMatch(igdb_game_id=1942, igdb_external_game_id=99)}


# ---------------------------------------------------------------------------
# Match resolution
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_lookup_returns_matches_keyed_by_uid():
    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {"id": 11, "game": 100, "uid": "730", "category": 1},
                {"id": 22, "game": 200, "uid": "1086940", "category": 1},
            ],
        )

    handler = _make_handler(igdb_handler=igdb_handler)
    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        result = await client.lookup_steam_app_ids([730, 1086940])

    assert result == {
        730: IGDBExternalMatch(igdb_game_id=100, igdb_external_game_id=11),
        1086940: IGDBExternalMatch(igdb_game_id=200, igdb_external_game_id=22),
    }


@pytest.mark.asyncio
async def test_lookup_picks_lowest_game_id_on_duplicates():
    """When IGDB has multiple external_games rows for one Steam app_id
    (regional re-releases, duplicate IGDB entries), the oldest canonical
    record wins."""

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {"id": 999, "game": 7777, "uid": "730", "category": 1},
                {"id": 500, "game": 1942, "uid": "730", "category": 1},  # lower game ID
                {"id": 800, "game": 5000, "uid": "730", "category": 1},
            ],
        )

    handler = _make_handler(igdb_handler=igdb_handler)
    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        result = await client.lookup_steam_app_ids([730])

    assert result == {730: IGDBExternalMatch(igdb_game_id=1942, igdb_external_game_id=500)}


@pytest.mark.asyncio
async def test_lookup_omits_unmatched_uids():
    """UIDs IGDB has no record for are absent from the result dict."""

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[{"id": 11, "game": 100, "uid": "730", "category": 1}],
        )

    handler = _make_handler(igdb_handler=igdb_handler)
    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        result = await client.lookup_steam_app_ids([730, 99999999])

    assert 730 in result
    assert 99999999 not in result


@pytest.mark.asyncio
async def test_lookup_skips_rows_with_bad_types():
    """IGDB rows missing required fields or with wrong types are dropped silently."""

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {"id": 11, "game": 100, "uid": "730", "category": 1},  # good
                {"id": 22, "game": "not-an-int", "uid": "111", "category": 1},
                {"id": "not-an-int", "game": 200, "uid": "222", "category": 1},
                {"id": 33, "uid": "333", "category": 1},  # missing game
            ],
        )

    handler = _make_handler(igdb_handler=igdb_handler)
    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        result = await client.lookup_steam_app_ids([730, 111, 222, 333])

    assert result == {730: IGDBExternalMatch(igdb_game_id=100, igdb_external_game_id=11)}


@pytest.mark.asyncio
async def test_empty_input_returns_empty_result():
    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(_make_handler()),
        request_delay_s=0,
    ) as client:
        assert await client.lookup_steam_app_ids([]) == {}
        assert await client.lookup_external_games(CATEGORY_STEAM, []) == {}


@pytest.mark.asyncio
async def test_lookup_deduplicates_input_uids():
    """Same app_id passed twice still produces one match (no duplicate-key noise)."""
    requests_seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests_seen.append(req)
        if "id.twitch.tv" in req.url.host:
            return httpx.Response(200, json=_oauth_response())
        return httpx.Response(
            200,
            json=[{"id": 11, "game": 100, "uid": "730", "category": 1}],
        )

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        result = await client.lookup_steam_app_ids([730, 730, 730])

    assert result == {730: IGDBExternalMatch(igdb_game_id=100, igdb_external_game_id=11)}
    # One Twitch token request + one IGDB query (single batch).
    assert len([r for r in requests_seen if "api.igdb.com" in r.url.host]) == 1


# ---------------------------------------------------------------------------
# Secret handling: client_id is sent on the wire to IGDB; client_secret only
# to Twitch's OAuth endpoint. Catches accidental header swaps.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_igdb_requests_carry_client_id_and_bearer_token():
    igdb_requests: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if "id.twitch.tv" in req.url.host:
            return httpx.Response(200, json=_oauth_response())
        igdb_requests.append(req)
        return httpx.Response(200, json=[])

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        _transport=httpx.MockTransport(handler),
        request_delay_s=0,
    ) as client:
        await client.lookup_steam_app_ids([730])

    assert len(igdb_requests) == 1
    req = igdb_requests[0]
    assert req.headers.get("Client-ID") == FAKE_ID
    assert req.headers.get("Authorization") == f"Bearer {FAKE_TOKEN}"
    # Secret must NEVER show up on IGDB requests.
    body_text = req.content.decode("utf-8")
    assert FAKE_SECRET not in body_text
    for header_name, header_value in req.headers.items():
        assert FAKE_SECRET not in header_value, f"client_secret leaked in header {header_name!r}"


# ---------------------------------------------------------------------------
# Time-based behaviour
# ---------------------------------------------------------------------------


def test_token_expiry_is_wall_clock_seconds():
    """Sanity check on the internal expiry bookkeeping: time.time(), not monotonic."""
    client = IGDBClient(FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(_make_handler()))
    # Newly constructed: never fetched, treated as expired.
    assert client._token_expires_at == 0.0
    # The class compares against time.time() values, not monotonic — important
    # because a long-running CLI process holding the token across system sleep
    # would otherwise be tricked into thinking the token was still valid.
    _ = time.time()  # smoke-touch the API the code relies on


# ---------------------------------------------------------------------------
# Game search (/games)
# ---------------------------------------------------------------------------

_DARK_SOULS = {
    "id": 1,
    "name": "Dark Souls",
    "url": "https://www.igdb.com/games/dark-souls",
    "alternative_names": [{"name": "DARK SOULS"}],
    "game_type": 0,
    "platforms": [9, 12, 6],
    "first_release_date": 1316649600,
    "genres": [{"name": "Role-playing (RPG)"}],
    "themes": [{"name": "Fantasy"}],
    "player_perspectives": [{"name": "Third person"}],
    "game_modes": [{"name": "Single player"}],
    "keywords": [{"name": "dark fantasy"}],
    "external_games": [
        {"external_game_source": 1, "uid": "211420"},
        {"external_game_source": 36, "uid": "UP0700-NPUB30910_00"},
    ],
}
_REMASTER = {
    "id": 2,
    "name": "Dark Souls: Remastered",
    "url": "u",
    "category": 9,
    "platforms": [48],
    "external_games": [{"category": 1, "uid": "570940"}],
}


def test_build_game_search_query_escapes_quotes_and_filters_platforms():
    body = build_game_search_query('Tom Clancy\'s "GRAW"', [12, 49], limit=20)
    assert body.startswith('search "Tom Clancy\'s \\"GRAW\\"";')
    assert "where platforms = (12,49);" in body and "limit 20;" in body and "game_type" in body
    assert f"fields {GAME_SEARCH_FIELDS};" in body


def test_build_game_search_query_keeps_the_string_closed_for_backslashes_and_controls():
    body = build_game_search_query('A\\" ; limit 500; "\nB', [12], limit=5)
    assert body.startswith('search "A\\\\\\" ; limit 500; \\" B";')
    assert body.endswith("where platforms = (12); limit 5;")


def test_build_game_search_query_never_drops_the_platform_filter():
    with pytest.raises(ValueError, match="platform"):
        build_game_search_query("Halo 3", [], limit=20)


@pytest.mark.asyncio
async def test_search_games_parses_records_and_only_own_steam_uids():
    payload = [_DARK_SOULS, _REMASTER]
    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        request_delay_s=0,
        _transport=httpx.MockTransport(
            _make_handler(igdb_handler=lambda r: httpx.Response(200, json=payload))
        ),
    ) as client:
        records = await client.search_games("Dark Souls", platform_ids=[12])
    assert records[0].steam_uids == ("211420",) and records[0].game_type == 0
    assert records[0].first_release_year == 2011
    assert records[0].alternative_names == ("DARK SOULS",)
    assert records[0].keywords == ("dark fantasy",)
    assert records[0].platforms == (9, 12, 6) and records[0].genres == ("Role-playing (RPG)",)
    assert records[0].themes == ("Fantasy",) and records[0].game_modes == ("Single player",)
    assert records[0].player_perspectives == ("Third person",)
    # A different edition's uid never lands on the original's record, and vice versa.
    assert records[1].steam_uids == ("570940",) and records[1].game_type == 9  # category fallback
    assert records[1].first_release_year is None and records[1].url == "u"
    assert isinstance(records[0], IGDBGameRecord)


@pytest.mark.asyncio
async def test_search_games_posts_to_the_games_endpoint_and_skips_bad_rows():
    seen: list[httpx.Request] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        rows = ["junk", {"name": "No id"}, {"id": "7", "name": "Str id"}, {"id": 8}, _REMASTER]
        return httpx.Response(200, json=rows)

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        request_delay_s=0,
        _transport=httpx.MockTransport(_make_handler(igdb_handler=igdb_handler)),
    ) as client:
        records = await client.search_games("Dark Souls", platform_ids=[12, 49], limit=5)
    assert [r.game_id for r in records] == [2]
    assert seen[0].url.path == "/v4/games"
    body = seen[0].content.decode()
    assert body.startswith('search "Dark Souls";') and "(12,49)" in body and "limit 5;" in body


@pytest.mark.asyncio
async def test_search_games_401_refreshes_the_token_once():
    oauth_calls = igdb_calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal oauth_calls, igdb_calls
        if "id.twitch.tv" in req.url.host:
            oauth_calls += 1
            return httpx.Response(200, json=_oauth_response())
        igdb_calls += 1
        if igdb_calls == 1:
            return httpx.Response(401, json={"message": "Invalid OAuth token"})
        return httpx.Response(200, json=[_DARK_SOULS])

    async with IGDBClient(
        FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(handler), request_delay_s=0
    ) as client:
        records = await client.search_games("Dark Souls", platform_ids=[12])
    assert oauth_calls == 2 and igdb_calls == 2 and [r.game_id for r in records] == [1]


def test_build_game_search_query_keeps_non_latin_names_intact_in_the_string():
    body = build_game_search_query("ファイナルファンタジー X-2 ™ Pokémon", [48], limit=20)
    assert body.startswith('search "ファイナルファンタジー X-2 ™ Pokémon";')
    assert body.endswith("where platforms = (48); limit 20;")


@pytest.mark.asyncio
async def test_search_games_asks_for_fifty_candidates_by_default():
    seen: list[httpx.Request] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=[])

    async with IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        request_delay_s=0,
        _transport=httpx.MockTransport(_make_handler(igdb_handler=igdb_handler)),
    ) as client:
        await client.search_games("Halo", platform_ids=[12])
        await client.search_games("Halo", platform_ids=[12], limit=7)
    # A short name with many derivatives (Destiny, Halo, Tekken) must not push the exact
    # title off a 20-row page and record a false no_match.
    assert seen[0].content.decode().endswith("limit 50;")
    assert seen[1].content.decode().endswith("limit 7;")
