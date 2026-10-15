"""Unit tests for ingestion parsers. No I/O."""

from datetime import UTC, datetime

import pytest

from hyperion.ingestion.errors import SteamApiError
from hyperion.ingestion.parsers import (
    parse_owned_games,
    parse_player_summary,
    parse_recently_played,
)

STEAM_ID = 76561197960287930


# ---------------------------------------------------------------------------
# parse_owned_games
# ---------------------------------------------------------------------------


def _owned_payload(games: list[dict]) -> dict:
    return {"response": {"game_count": len(games), "games": games}}


def test_parse_owned_games_happy_path():
    payload = _owned_payload(
        [
            {
                "appid": 440,
                "playtime_forever": 120,
                "playtime_windows_forever": 100,
                "playtime_mac_forever": 10,
                "playtime_linux_forever": 10,
                "playtime_deck_forever": 0,
                "rtime_last_played": 1700000000,
            }
        ]
    )
    rows = parse_owned_games(payload, STEAM_ID)
    assert len(rows) == 1
    r = rows[0]
    assert r.app_id == 440
    assert r.playtime_forever == 120
    assert r.playtime_windows_forever == 100
    assert r.rtime_last_played == datetime.fromtimestamp(1700000000, tz=UTC)


def test_parse_owned_games_rtime_zero_becomes_none():
    payload = _owned_payload(
        [
            {
                "appid": 730,
                "playtime_forever": 0,
                "playtime_windows_forever": 0,
                "playtime_mac_forever": 0,
                "playtime_linux_forever": 0,
                "playtime_deck_forever": 0,
                "rtime_last_played": 0,
            }
        ]
    )
    rows = parse_owned_games(payload, STEAM_ID)
    assert rows[0].rtime_last_played is None


def test_parse_owned_games_missing_rtime_becomes_none():
    payload = _owned_payload(
        [
            {
                "appid": 730,
                "playtime_forever": 5,
                "playtime_windows_forever": 5,
                "playtime_mac_forever": 0,
                "playtime_linux_forever": 0,
                "playtime_deck_forever": 0,
            }
        ]
    )
    rows = parse_owned_games(payload, STEAM_ID)
    assert rows[0].rtime_last_played is None


def test_parse_owned_games_missing_response_key():
    with pytest.raises(SteamApiError):
        parse_owned_games({}, STEAM_ID)


def test_parse_owned_games_missing_games_key():
    with pytest.raises(SteamApiError):
        parse_owned_games({"response": {}}, STEAM_ID)


def test_parse_owned_games_not_dict():
    with pytest.raises(SteamApiError):
        parse_owned_games("bad", STEAM_ID)


def test_parse_owned_games_game_missing_appid():
    payload = _owned_payload([{"playtime_forever": 10}])
    with pytest.raises(SteamApiError):
        parse_owned_games(payload, STEAM_ID)


def test_parse_owned_games_error_message_safe():
    try:
        parse_owned_games({"response": "INJECTED_VALUE"}, STEAM_ID)
    except SteamApiError as exc:
        assert "INJECTED_VALUE" not in str(exc)


# ---------------------------------------------------------------------------
# parse_recently_played
# ---------------------------------------------------------------------------


def _recent_payload(games: list[dict] | None) -> dict:
    if games is None:
        return {"response": {}}
    return {"response": {"total_count": len(games), "games": games}}


def test_parse_recently_played_happy_path():
    payload = _recent_payload([{"appid": 440, "playtime_2weeks": 60}])
    result = parse_recently_played(payload)
    assert result == {440: 60}


def test_parse_recently_played_empty_games_key():
    with pytest.raises(SteamApiError):
        parse_recently_played(_recent_payload(None))


def test_parse_recently_played_empty_list():
    result = parse_recently_played(_recent_payload([]))
    assert result == {}


def test_parse_recently_played_missing_response():
    with pytest.raises(SteamApiError):
        parse_recently_played({})


def test_parse_recently_played_not_dict():
    with pytest.raises(SteamApiError):
        parse_recently_played("bad")


# ---------------------------------------------------------------------------
# parse_player_summary
# ---------------------------------------------------------------------------


def _summary_payload(player: dict) -> dict:
    return {"response": {"players": [player]}}


_VALID_PLAYER = {
    "steamid": str(STEAM_ID),
    "personaname": "Dennie",
    "avatarfull": "https://example.com/avatar.jpg",
    "profileurl": "https://steamcommunity.com/id/dennie/",
}


def test_parse_player_summary_happy_path():
    row = parse_player_summary(_summary_payload(_VALID_PLAYER), STEAM_ID)
    assert row.persona_name == "Dennie"
    assert row.avatar_url == "https://example.com/avatar.jpg"
    assert row.last_logoff is None


def test_parse_player_summary_with_lastlogoff():
    player = {**_VALID_PLAYER, "lastlogoff": 1700000000}
    row = parse_player_summary(_summary_payload(player), STEAM_ID)
    assert row.last_logoff == datetime.fromtimestamp(1700000000, tz=UTC)


def test_parse_player_summary_missing_players():
    with pytest.raises(SteamApiError):
        parse_player_summary({"response": {}}, STEAM_ID)


def test_parse_player_summary_multiple_players():
    payload = {"response": {"players": [_VALID_PLAYER, _VALID_PLAYER]}}
    with pytest.raises(SteamApiError):
        parse_player_summary(payload, STEAM_ID)


def test_parse_player_summary_missing_required_field():
    player = dict(_VALID_PLAYER)
    del player["personaname"]
    with pytest.raises(SteamApiError):
        parse_player_summary(_summary_payload(player), STEAM_ID)


def test_parse_player_summary_not_dict():
    with pytest.raises(SteamApiError):
        parse_player_summary("bad", STEAM_ID)
