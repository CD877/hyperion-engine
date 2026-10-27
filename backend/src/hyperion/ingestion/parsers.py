"""Strict pure Steam parsing. Malformed/blocked data never implies complete empty."""

from dataclasses import dataclass
from datetime import UTC, datetime

from hyperion.ingestion.errors import ProviderBlocked, SteamApiError


@dataclass(frozen=True)
class AchievementRow:
    steam_id: int
    app_id: int
    api_name: str
    achieved: bool
    unlock_time: datetime | None
    # Steam's localized text (``l=en``); None when the payload omits it, never "".
    name: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class AchievementPctRow:
    app_id: int
    api_name: str
    percent: float
    observed_at: datetime | None = None


@dataclass(frozen=True)
class OwnedGameRow:
    steam_id: int
    app_id: int
    playtime_forever: int
    playtime_windows_forever: int
    playtime_mac_forever: int
    playtime_linux_forever: int
    playtime_deck_forever: int
    rtime_last_played: datetime | None
    name: str | None = None


@dataclass(frozen=True)
class PlayerSummaryRow:
    steam_id: int
    persona_name: str
    avatar_url: str
    profile_url: str
    last_logoff: datetime | None


def _integer(value: object, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < (1 if positive else 0):
        raise SteamApiError("malformed Steam integer")
    return value


def _rtime_to_dt(value: object) -> datetime | None:
    if value is None or value == 0:
        return None
    value = _integer(value)
    try:
        timestamp = datetime.fromtimestamp(value, tz=UTC)
    except (ValueError, OverflowError, OSError):
        raise SteamApiError("malformed Steam timestamp") from None
    if timestamp > datetime.now(UTC):
        raise SteamApiError("future Steam timestamp")
    return timestamp


def _response(payload: object, name: str) -> dict[str, object]:
    if not isinstance(payload, dict) or not isinstance(payload.get(name), dict):
        raise SteamApiError("malformed Steam response")
    return payload[name]  # type: ignore[no-any-return]


def parse_owned_games(payload: object, steam_id: int) -> list[OwnedGameRow]:
    response = _response(payload, "response")
    games = response.get("games")
    if "game_count" not in response:
        if games is None:
            raise ProviderBlocked("private_or_unavailable")
        raise SteamApiError("incomplete owned games response")
    count = _integer(response["game_count"])
    if count == 0 and games is None:
        games = []
    if not isinstance(games, list) or count != len(games):
        raise SteamApiError("incomplete owned games response")
    rows = []
    seen = set()
    for item in games:
        if not isinstance(item, dict):
            raise SteamApiError("malformed owned game")
        app_id = _integer(item.get("appid"), positive=True)
        if app_id in seen:
            raise SteamApiError("duplicate owned identity")
        seen.add(app_id)
        values = [
            _integer(item.get(key, 0))
            for key in (
                "playtime_forever",
                "playtime_windows_forever",
                "playtime_mac_forever",
                "playtime_linux_forever",
                "playtime_deck_forever",
            )
        ]
        rows.append(
            OwnedGameRow(
                steam_id,
                app_id,
                values[0],
                values[1],
                values[2],
                values[3],
                values[4],
                _rtime_to_dt(item.get("rtime_last_played")),
                item.get("name") if isinstance(item.get("name"), str) else None,
            )
        )
    return rows


def parse_recently_played(payload: object) -> dict[int, int]:
    response = _response(payload, "response")
    games = response.get("games")
    if games is None and response.get("total_count") == 0:
        return {}
    if not isinstance(games, list):
        raise ProviderBlocked("private_or_unavailable")
    if "total_count" in response and _integer(response["total_count"]) != len(games):
        raise SteamApiError("incomplete recently played response")
    rows = {}
    for item in games:
        if not isinstance(item, dict):
            raise SteamApiError("malformed recently played response")
        app_id = _integer(item.get("appid"), positive=True)
        if app_id in rows:
            raise SteamApiError("duplicate recently played identity")
        rows[app_id] = _integer(item.get("playtime_2weeks"))
    return rows


def parse_player_summary(payload: object, steam_id: int) -> PlayerSummaryRow:
    response = _response(payload, "response")
    players = response.get("players")
    if not isinstance(players, list) or len(players) != 1 or not isinstance(players[0], dict):
        raise SteamApiError("malformed player summary")
    item = players[0]
    if str(item.get("steamid")) != str(steam_id):
        raise SteamApiError("mismatched player summary identity")
    values = [item.get(key) for key in ("personaname", "avatarfull", "profileurl")]
    if any(not isinstance(v, str) for v in values):
        raise SteamApiError("malformed player summary")
    return PlayerSummaryRow(
        steam_id,
        str(values[0]),
        str(values[1]),
        str(values[2]),
        _rtime_to_dt(item.get("lastlogoff")),
    )


def parse_player_achievements(payload: object, steam_id: int, app_id: int) -> list[AchievementRow]:
    stats = _response(payload, "playerstats")
    if "steamID" in stats and str(stats["steamID"]) != str(steam_id):
        raise SteamApiError("mismatched achievement identity")
    if "success" not in stats or stats["success"] not in (True, False):
        raise SteamApiError("missing achievement result")
    if not stats["success"]:
        error = str(stats.get("error", "")).lower()
        if "no stats" in error or "no achievement" in error:
            return []
        raise ProviderBlocked("private_or_unavailable")
    entries = stats.get("achievements")
    if "achievements" not in stats and isinstance(stats.get("gameName"), str):
        # Steam names the game and lists no achievements at all: a game with a stats
        # schema but no achievements (live 2026-10-27: Dota 2, Magicka: Wizard Wars, a
        # Skullgirls beta). That is an explicit complete empty, not a malformed body; a
        # success without a game name still fails closed below.
        return []
    if not isinstance(entries, list):
        raise SteamApiError("malformed achievements")
    rows = []
    for item in entries:
        if not isinstance(item, dict) or not isinstance(item.get("apiname"), str):
            raise SteamApiError("malformed achievement")
        if "achieved" not in item:
            raise SteamApiError("missing achievement flag")
        flag = item["achieved"]
        if flag not in (0, 1) or isinstance(flag, str):
            raise SteamApiError("malformed achievement flag")
        achieved = bool(flag)
        name, description = item.get("name"), item.get("description")
        rows.append(
            AchievementRow(
                steam_id,
                app_id,
                item["apiname"],
                achieved,
                _rtime_to_dt(item.get("unlocktime")) if achieved else None,
                name if isinstance(name, str) and name.strip() else None,
                description if isinstance(description, str) and description.strip() else None,
            )
        )
    return rows


def parse_achievement_percentages(payload: object, app_id: int) -> list[AchievementPctRow]:
    outer = _response(payload, "achievementpercentages")
    entries = outer.get("achievements")
    if not isinstance(entries, list):
        raise SteamApiError("malformed global percentages")
    rows = []
    for item in entries:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise SteamApiError("malformed global percentage")
        try:
            percent = float(item["percent"])
        except (KeyError, TypeError, ValueError):
            raise SteamApiError("malformed global percentage") from None
        if not 0 <= percent <= 100:
            raise SteamApiError("malformed global percentage")
        rows.append(AchievementPctRow(app_id, item["name"], percent))
    return rows
