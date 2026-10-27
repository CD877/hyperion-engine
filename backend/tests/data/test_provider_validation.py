from datetime import UTC, datetime

import pytest

from hyperion.ingestion.errors import ProviderBlocked, SteamApiError
from hyperion.ingestion.parsers import (
    parse_owned_games,
    parse_player_achievements,
    parse_player_summary,
    parse_recently_played,
)

NOW = datetime(2026, 10, 15, tzinfo=UTC)


def test_negative_and_future_values_rejected():
    with pytest.raises(SteamApiError):
        parse_owned_games(
            {"response": {"game_count": 1, "games": [{"appid": 1, "playtime_forever": -1}]}}, 101
        )
    with pytest.raises(SteamApiError):
        parse_owned_games(
            {
                "response": {
                    "game_count": 1,
                    "games": [{"appid": 1, "rtime_last_played": 99999999999999}],
                }
            },
            101,
        )
    with pytest.raises(SteamApiError):
        parse_recently_played({"response": {}})
    with pytest.raises(ProviderBlocked):
        parse_player_achievements(
            {"playerstats": {"success": False, "error": "Profile is not public"}}, 101, 1
        )


def test_complete_empty_vs_missing_and_summary_identity():
    assert parse_owned_games({"response": {"games": [], "game_count": 0}}, 101) == []
    with pytest.raises(SteamApiError):
        parse_owned_games({"response": {"game_count": 2}}, 101)
    with pytest.raises(SteamApiError):
        parse_player_summary(
            {
                "response": {
                    "players": [
                        {"steamid": "202", "personaname": "x", "avatarfull": "", "profileurl": ""}
                    ]
                }
            },
            101,
        )


def test_achievement_text_is_kept_when_present_and_never_invented():
    rows = parse_player_achievements(
        {
            "playerstats": {
                "success": True,
                "achievements": [
                    {
                        "apiname": "END",
                        "achieved": 1,
                        "unlocktime": 1700000000,
                        "name": "Bittersweet",
                        "description": "Complete the game",
                    },
                    {"apiname": "BLANK", "achieved": 0, "name": "   ", "description": 7},
                    {"apiname": "NONE", "achieved": 0},
                ],
            }
        },
        101,
        1,
    )
    assert (rows[0].name, rows[0].description) == ("Bittersweet", "Complete the game")
    assert (rows[1].name, rows[1].description) == (None, None)
    assert (rows[2].name, rows[2].description) == (None, None)


def test_a_named_game_without_achievements_is_an_explicit_empty_never_malformed():
    # Live 2026-10-27: Dota 2 and two betas answer success with a game name and no
    # "achievements" key at all. The game has a stats schema but no achievements.
    assert (
        parse_player_achievements(
            {"playerstats": {"steamID": "101", "gameName": "Dota 2", "success": True}}, 101, 570
        )
        == []
    )
    # Without the game name the body proves nothing and still fails closed.
    with pytest.raises(SteamApiError):
        parse_player_achievements({"playerstats": {"steamID": "101", "success": True}}, 101, 570)
    # An "achievements" key that is present but not a list is still malformed.
    with pytest.raises(SteamApiError):
        parse_player_achievements(
            {"playerstats": {"gameName": "Dota 2", "success": True, "achievements": {}}}, 101, 570
        )
