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
