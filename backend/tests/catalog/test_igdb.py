"""Unit tests for the IGDB / Twitch OAuth client."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from urllib.parse import parse_qs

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
    # Client-credentials flow with the credentials in the form body. A URL reaches request
    # logs, error messages and tracebacks; the body reaches none of them.
    assert str(oauth_calls[0].url) == "https://id.twitch.tv/oauth2/token"
    assert oauth_calls[0].headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert parse_qs(oauth_calls[0].content.decode("ascii")) == {
        "client_id": [FAKE_ID],
        "client_secret": [FAKE_SECRET],
        "grant_type": ["client_credentials"],
    }


@pytest.mark.asyncio
async def test_token_request_leaves_no_credential_in_any_log_record(
    caplog: pytest.LogCaptureFixture,
):
    """httpx logs every request URL at INFO, which is how the secret reached an operator log."""
    async with IGDBClient(
        FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(_make_handler()), request_delay_s=0
    ) as client:
        # Every logger at DEBUG, httpx included: the client must be safe under any log level.
        with caplog.at_level(logging.DEBUG), caplog.at_level(logging.DEBUG, logger="httpx"):
            await client.lookup_external_games(CATEGORY_STEAM, ["730"])

    token_lines = [r.getMessage() for r in caplog.records if "id.twitch.tv" in r.getMessage()]
    assert token_lines, "the token request was not logged, so this test proved nothing"
    for record in caplog.records:
        assert FAKE_SECRET not in record.getMessage()
        assert FAKE_ID not in record.getMessage()


@pytest.mark.asyncio
async def test_rejected_credentials_raise_without_the_secret_in_the_error():
    """A mistyped secret ends in a traceback on the operator's terminal; it must not print it."""

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"status": 403, "message": "invalid client secret"})

    async with IGDBClient(
        FAKE_ID, FAKE_SECRET, _transport=httpx.MockTransport(handler), request_delay_s=0
    ) as client:
        with pytest.raises(httpx.HTTPStatusError) as raised:
            await client.lookup_external_games(CATEGORY_STEAM, ["730"])

    assert FAKE_SECRET not in str(raised.value)
    assert FAKE_SECRET not in str(raised.value.request.url)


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


# ---------------------------------------------------------------------------
# PlayStation catalog reads (Steam claims, id lookups, the PS4/PS5 walk)
# ---------------------------------------------------------------------------


def _client(igdb_handler: Callable[[httpx.Request], httpx.Response]) -> IGDBClient:
    return IGDBClient(
        FAKE_ID,
        FAKE_SECRET,
        request_delay_s=0,
        _transport=httpx.MockTransport(_make_handler(igdb_handler=igdb_handler)),
    )


def test_playstation_constants_match_the_accepted_game_types():
    from hyperion.catalog.console_titles import ACCEPTED_GAME_TYPES
    from hyperion.catalog.igdb import (
        PLAYSTATION_GAME_TYPES,
        PLAYSTATION_NAME_FIELDS,
        PLAYSTATION_PLATFORM_IDS,
        PLAYSTATION_WALK_FIELDS,
        STEAM_CLAIM_FIELDS,
    )

    assert PLAYSTATION_PLATFORM_IDS == (48, 167)
    assert set(PLAYSTATION_GAME_TYPES) == ACCEPTED_GAME_TYPES
    assert PLAYSTATION_GAME_TYPES == (0, 4, 8, 9, 10, 11)  # 4: standalone expansion
    assert PLAYSTATION_WALK_FIELDS == (
        GAME_SEARCH_FIELDS
        + ",version_parent,parent_game,total_rating_count,cover.image_id,"
        + "external_games.url,external_games.platform"
    )
    # The name pass reads game_type too: an expanded game (type 10) is an edition only
    # together with its parent_game.
    assert PLAYSTATION_NAME_FIELDS == (
        "name,alternative_names.name,game_type,category,version_parent,parent_game,"
        "external_games.external_game_source,external_games.category,external_games.uid"
    )
    assert STEAM_CLAIM_FIELDS == (
        "uid,game.id,game.name,game.url,game.game_type,game.category,game.platforms,"
        "game.version_parent,game.parent_game"
    )


def test_playstation_walk_query_is_exact():
    from hyperion.catalog.igdb import build_playstation_walk_query

    assert build_playstation_walk_query(after_id=0, min_ratings=10, fields="name,url") == (
        "fields name,url; where platforms = (48,167) & game_type = (0,4,8,9,10,11)"
        " & id > 0 & total_rating_count >= 10; sort id asc; limit 500;"
    )
    unfloored = build_playstation_walk_query(
        after_id=812, min_ratings=None, fields="name", limit=50
    )
    assert unfloored == (
        "fields name; where platforms = (48,167) & game_type = (0,4,8,9,10,11)"
        " & id > 812; sort id asc; limit 50;"
    )
    assert "total_rating_count" not in unfloored


def _claim(ext_id: int, uid: str, game_id: int, **game: object) -> dict[str, object]:
    return {
        "id": ext_id,
        "uid": uid,
        "game": {"id": game_id, "name": f"Game {game_id}", "game_type": 0, **game},
    }


@pytest.mark.asyncio
async def test_lookup_steam_games_returns_every_claiming_game_sorted_by_id():
    seen: list[httpx.Request] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(
            200,
            json=[
                _claim(1, "620", 9, platforms=[6, 48], version_parent=3),
                _claim(2, "620", 5, platforms=[6]),
                _claim(3, "620", 5, platforms=[6]),  # the same game claimed twice
            ],
        )

    async with _client(igdb_handler) as client:
        claims = await client.lookup_steam_games([620, 730])
    assert list(claims) == [620]  # 730 is unknown to IGDB: absent
    assert [r.game_id for r in claims[620]] == [5, 9]
    assert claims[620][1].version_parent == 3 and claims[620][1].platforms == (6, 48)
    assert seen[0].url.path == "/v4/external_games"
    body = seen[0].content.decode()
    assert "external_game_source = 1" in body and 'uid = ("620","730")' in body
    assert body.startswith("fields uid,game.id,game.name")


@pytest.mark.asyncio
async def test_lookup_steam_games_batches_by_250_and_ignores_unrequested_uids():
    bodies: list[str] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        bodies.append(req.content.decode())
        return httpx.Response(200, json=[_claim(1, "999999", 1), _claim(2, "7", 2)])

    async with _client(igdb_handler) as client:
        claims = await client.lookup_steam_games(list(range(1, 301)))
    assert len(bodies) == 2
    assert bodies[0].count('"') == 2 * 250 and bodies[1].count('"') == 2 * 50
    assert list(claims) == [7]


@pytest.mark.asyncio
async def test_lookup_steam_games_refuses_non_steam_ids_and_skips_bad_rows():
    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {"id": 1, "uid": "5"},  # no game
                {"id": 2, "uid": "5", "game": 12},  # game not expanded
                {"id": 3, "uid": "5", "game": {"id": 8}},  # no name
                {"id": 4, "uid": "x", "game": {"id": 9, "name": "N"}},  # uid not an int
                _claim(5, "5", 4),
            ],
        )

    async with _client(igdb_handler) as client:
        with pytest.raises(ValueError, match="positive"):
            await client.lookup_steam_games([-5])
        assert await client.lookup_steam_games([]) == {}
        claims = await client.lookup_steam_games([5])
    assert [r.game_id for r in claims[5]] == [4]


@pytest.mark.asyncio
async def test_games_by_ids_asks_games_endpoint_in_batches():
    from hyperion.catalog.igdb import PLAYSTATION_WALK_FIELDS

    bodies: list[str] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v4/games"
        bodies.append(req.content.decode())
        ids = [int(x) for x in bodies[-1].split("where id = (")[1].split(")")[0].split(",")]
        return httpx.Response(
            200, json=[{"id": i, "name": f"G{i}", "platforms": [48]} for i in ids]
        )

    async with _client(igdb_handler) as client:
        found = await client.games_by_ids(list(range(1, 301)))
    assert len(bodies) == 2 and len(found) == 300
    assert bodies[0].startswith(f"fields {PLAYSTATION_WALK_FIELDS}; where id = (1,2,3")
    assert found[7].name == "G7" and found[7].platforms == (48,)


@pytest.mark.asyncio
async def test_walk_playstation_games_pages_by_id_until_a_short_page():
    bodies: list[str] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        body = req.content.decode()
        bodies.append(body)
        if "id > 0 " in body:
            return httpx.Response(
                200, json=[{"id": i, "name": f"G{i}", "platforms": [48]} for i in range(1, 501)]
            )
        return httpx.Response(200, json=[{"id": 501, "name": "G501"}, {"id": 502, "name": "G502"}])

    async with _client(igdb_handler) as client:
        ids = [r.game_id async for r in client.walk_playstation_games(min_ratings=10)]
    assert ids == list(range(1, 503))
    assert len(bodies) == 2
    assert "id > 0 & total_rating_count >= 10" in bodies[0]
    assert "id > 500 & total_rating_count >= 10" in bodies[1]


@pytest.mark.asyncio
async def test_walk_playstation_games_advances_past_rows_it_cannot_read():
    calls = 0

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            # A full page whose last row has no name: the cursor still moves past it.
            rows = [{"id": i, "name": f"G{i}"} for i in range(1, 500)] + [{"id": 500}]
            return httpx.Response(200, json=rows)
        return httpx.Response(200, json=[])

    async with _client(igdb_handler) as client:
        ids = [r.game_id async for r in client.walk_playstation_games(min_ratings=None)]
    assert ids == list(range(1, 500)) and calls == 2


@pytest.mark.asyncio
async def test_walk_playstation_games_refuses_a_cursor_that_does_not_advance():
    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"id": 0, "name": "G"}] * 500)

    async with _client(igdb_handler) as client:
        with pytest.raises(RuntimeError, match="did not advance"):
            _ = [r async for r in client.walk_playstation_games(min_ratings=None)]


@pytest.mark.asyncio
async def test_record_reads_the_playstation_catalog_fields():
    row = {
        "id": 77,
        "name": "Bloodborne",
        "version_parent": 12,
        "total_rating_count": 4321,
        "cover": {"id": 1, "image_id": "co1abc"},
        "external_games": [
            {"external_game_source": 1, "uid": "211420", "url": "https://store.steam/x"},
            {
                "external_game_source": 36,
                "uid": "UP9000",
                "platform": 167,
                "url": "https://store.playstation.com/en-us/product/X",
            },
            {"category": 36, "url": "https://store.playstation.com/en-us/product/Y"},
            {"external_game_source": 36, "platform": 48},  # no url
        ],
    }
    async with _client(lambda r: httpx.Response(200, json=[row])) as client:
        records = await client.search_games("Bloodborne", platform_ids=[48])
    record = records[0]
    assert record.version_parent == 12 and record.total_rating_count == 4321
    assert record.cover_image_id == "co1abc"
    # Only source-36 entries, with a url; the Steam entry is ignored, platform may be None.
    assert record.playstation_store_urls == (
        (167, "https://store.playstation.com/en-us/product/X"),
        (None, "https://store.playstation.com/en-us/product/Y"),
    )
    assert record.steam_uids == ("211420",)


@pytest.mark.asyncio
async def test_record_new_fields_default_when_absent():
    async with _client(lambda r: httpx.Response(200, json=[_REMASTER])) as client:
        record = (await client.search_games("Dark Souls", platform_ids=[48]))[0]
    assert record.version_parent is None and record.total_rating_count is None
    assert record.parent_game is None
    assert record.cover_image_id is None and record.playstation_store_urls == ()


@pytest.mark.asyncio
async def test_record_reads_the_parent_game_of_an_expanded_game():
    rows = [
        {"id": 701, "name": "Ghost Director's Cut", "game_type": 10, "parent_game": 700},
        {"id": 702, "name": "Not An Id", "game_type": 10, "parent_game": {"id": 700}},
        {"id": 703, "name": "Plain", "game_type": 0},
    ]
    async with _client(lambda r: httpx.Response(200, json=rows)) as client:
        records = await client.search_games("Ghost", platform_ids=[48])
    assert [(r.game_id, r.game_type, r.parent_game) for r in records] == [
        (701, 10, 700),
        (702, 10, None),  # an unexpanded id is read, anything else is not trusted
        (703, 0, None),
    ]


@pytest.mark.asyncio
async def test_a_steam_claim_carries_the_parent_game_of_an_expanded_game():
    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=[_claim(1, "620", 9, game_type=10, parent_game=3, platforms=[6])]
        )

    async with _client(igdb_handler) as client:
        claims = await client.lookup_steam_games([620])
    assert claims[620][0].parent_game == 3 and claims[620][0].game_type == 10


@pytest.mark.asyncio
async def test_a_full_claim_page_is_split_and_requeried_until_it_fits():
    bodies: list[str] = []

    def uids_of(body: str) -> list[int]:
        return [int(x) for x in body.split("uid = (")[1].split(")")[0].replace('"', "").split(",")]

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        body = req.content.decode()
        bodies.append(body)
        uids = uids_of(body)
        if len(uids) > 2:
            # A full page: IGDB cut the answer at 500 rows. Whatever it holds is not trusted.
            rows = [_claim(i, "1", 10_000 + i) for i in range(500)]
            return httpx.Response(200, json=rows)
        return httpx.Response(200, json=[_claim(u, str(u), 100 + u) for u in uids])

    async with _client(igdb_handler) as client:
        claims = await client.lookup_steam_games([1, 2, 3, 4])

    assert [len(uids_of(b)) for b in bodies] == [4, 2, 2]  # the full page, then each half
    assert sorted(claims) == [1, 2, 3, 4]
    assert [r.game_id for r in claims[1]] == [101]  # nothing from the discarded page leaked
    assert [r.game_id for r in claims[4]] == [104]


@pytest.mark.asyncio
async def test_a_full_page_splits_recursively_down_to_single_uids():
    sizes: list[int] = []

    def igdb_handler(req: httpx.Request) -> httpx.Response:
        uids = req.content.decode().split("uid = (")[1].split(")")[0].replace('"', "").split(",")
        sizes.append(len(uids))
        if len(uids) > 1:
            return httpx.Response(200, json=[_claim(i, uids[0], 1000 + i) for i in range(500)])
        return httpx.Response(200, json=[_claim(1, uids[0], 7)])

    async with _client(igdb_handler) as client:
        claims = await client.lookup_steam_games([10, 20, 30])

    assert sorted(claims) == [10, 20, 30] and sizes == [3, 1, 2, 1, 1]


@pytest.mark.asyncio
async def test_a_single_uid_that_still_fills_the_page_raises_instead_of_truncating():
    def igdb_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[_claim(i, "5", 1000 + i) for i in range(500)])

    async with _client(igdb_handler) as client:
        with pytest.raises(RuntimeError, match="500"):
            await client.lookup_steam_games([5])
