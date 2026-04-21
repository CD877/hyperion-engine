"""Pure parsing functions: raw Steam API JSON → typed domain objects.

No I/O. No side effects. Safe to test without network or DB.
All error messages are sanitized — no raw payload values interpolated (SR4).
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from hyperion.ingestion.errors import SteamApiError


@dataclass(frozen=True)
class AchievementRow:
    steam_id: int
    app_id: int
    api_name: str
    achieved: bool
    unlock_time: datetime | None


@dataclass(frozen=True)
class AchievementPctRow:
    app_id: int
    api_name: str
    percent: float


@dataclass(frozen=True)
class OwnedGameRow:
    steam_id: int
    app_id: int
    playtime_forever: int
    playtime_windows_forever: int
    playtime_mac_forever: int
    playtime_linux_forever: int
    playtime_deck_forever: int
    rtime_last_played: datetime | None  # None when Steam returned 0


@dataclass(frozen=True)
class PlayerSummaryRow:
    steam_id: int
    persona_name: str
    avatar_url: str
    profile_url: str
    last_logoff: datetime | None


def _rtime_to_dt(value: object) -> datetime | None:
    if not isinstance(value, int) or value == 0:
        return None
    return datetime.fromtimestamp(value, tz=UTC)


def parse_owned_games(payload: object, steam_id: int) -> list[OwnedGameRow]:
    if not isinstance(payload, dict):
        raise SteamApiError("malformed GetOwnedGames response")
    response = payload.get("response")
    if not isinstance(response, dict):
        raise SteamApiError("malformed GetOwnedGames response")
    games = response.get("games")
    if not isinstance(games, list):
        raise SteamApiError("malformed GetOwnedGames response")

    rows: list[OwnedGameRow] = []
    for entry in games:
        if not isinstance(entry, dict):
            raise SteamApiError("malformed GetOwnedGames response")
        app_id = entry.get("appid")
        if not isinstance(app_id, int):
            raise SteamApiError("malformed GetOwnedGames response")
        rows.append(
            OwnedGameRow(
                steam_id=steam_id,
                app_id=app_id,
                playtime_forever=int(entry.get("playtime_forever") or 0),
                playtime_windows_forever=int(entry.get("playtime_windows_forever") or 0),
                playtime_mac_forever=int(entry.get("playtime_mac_forever") or 0),
                playtime_linux_forever=int(entry.get("playtime_linux_forever") or 0),
                playtime_deck_forever=int(entry.get("playtime_deck_forever") or 0),
                rtime_last_played=_rtime_to_dt(entry.get("rtime_last_played")),
            )
        )
    return rows


def parse_recently_played(payload: object) -> dict[int, int]:
    """Returns {app_id: playtime_2weeks_minutes}. Empty dict when no recent games."""
    if not isinstance(payload, dict):
        raise SteamApiError("malformed GetRecentlyPlayedGames response")
    response = payload.get("response")
    if not isinstance(response, dict):
        raise SteamApiError("malformed GetRecentlyPlayedGames response")
    games = response.get("games")
    if not games:
        return {}
    if not isinstance(games, list):
        raise SteamApiError("malformed GetRecentlyPlayedGames response")

    result: dict[int, int] = {}
    for entry in games:
        if not isinstance(entry, dict):
            raise SteamApiError("malformed GetRecentlyPlayedGames response")
        app_id = entry.get("appid")
        playtime = entry.get("playtime_2weeks")
        if not isinstance(app_id, int) or not isinstance(playtime, int):
            raise SteamApiError("malformed GetRecentlyPlayedGames response")
        result[app_id] = playtime
    return result


def parse_player_summary(payload: object, steam_id: int) -> PlayerSummaryRow:
    if not isinstance(payload, dict):
        raise SteamApiError("malformed GetPlayerSummaries response")
    response = payload.get("response")
    if not isinstance(response, dict):
        raise SteamApiError("malformed GetPlayerSummaries response")
    players = response.get("players")
    if not isinstance(players, list) or len(players) != 1:
        raise SteamApiError("malformed GetPlayerSummaries response")
    p = players[0]
    if not isinstance(p, dict):
        raise SteamApiError("malformed GetPlayerSummaries response")

    persona_name = p.get("personaname")
    avatar_url = p.get("avatarfull")
    profile_url = p.get("profileurl")
    if (
        not isinstance(persona_name, str)
        or not isinstance(avatar_url, str)
        or not isinstance(profile_url, str)
    ):
        raise SteamApiError("malformed GetPlayerSummaries response")

    return PlayerSummaryRow(
        steam_id=steam_id,
        persona_name=persona_name,
        avatar_url=avatar_url,
        profile_url=profile_url,
        last_logoff=_rtime_to_dt(p.get("lastlogoff")),
    )


def parse_player_achievements(payload: object, steam_id: int, app_id: int) -> list[AchievementRow]:
    """Parse GetPlayerAchievements response. Returns [] when game has no stats."""
    if not isinstance(payload, dict):
        raise SteamApiError("malformed GetPlayerAchievements response")
    stats = payload.get("playerstats")
    if not isinstance(stats, dict):
        raise SteamApiError("malformed GetPlayerAchievements response")
    # success=0 means game has no achievement schema — treat as empty
    if not stats.get("success", True):
        return []
    achievements = stats.get("achievements")
    if not isinstance(achievements, list):
        return []

    rows: list[AchievementRow] = []
    for entry in achievements:
        if not isinstance(entry, dict):
            continue
        api_name = entry.get("apiname")
        if not isinstance(api_name, str):
            continue
        achieved = bool(entry.get("achieved", 0))
        rows.append(
            AchievementRow(
                steam_id=steam_id,
                app_id=app_id,
                api_name=api_name,
                achieved=achieved,
                unlock_time=_rtime_to_dt(entry.get("unlocktime")) if achieved else None,
            )
        )
    return rows


def parse_achievement_percentages(payload: object, app_id: int) -> list[AchievementPctRow]:
    """Parse GetGlobalAchievementPercentagesForApp response."""
    if not isinstance(payload, dict):
        return []
    outer = payload.get("achievementpercentages")
    if not isinstance(outer, dict):
        return []
    achievements = outer.get("achievements")
    if not isinstance(achievements, list):
        return []

    rows: list[AchievementPctRow] = []
    for entry in achievements:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        pct = entry.get("percent")
        if not isinstance(name, str):
            continue
        try:
            rows.append(AchievementPctRow(app_id=app_id, api_name=name, percent=float(pct or 0)))
        except (TypeError, ValueError):
            continue
    return rows
