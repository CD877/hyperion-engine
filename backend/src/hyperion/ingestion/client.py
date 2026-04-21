"""Steam API HTTP client.

Wraps httpx.AsyncClient with:
- HTTPS enforcement (SR3)
- Key masking in all log lines (SR5)
- Tenacity retries on 5xx/429 and transport errors
- Typed return values via domain dataclasses from parsers.py
"""

import logging
import re

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from hyperion.config import get_settings
from hyperion.ingestion.errors import SteamApiError
from hyperion.ingestion.parsers import (
    AchievementPctRow,
    AchievementRow,
    OwnedGameRow,
    PlayerSummaryRow,
    parse_achievement_percentages,
    parse_owned_games,
    parse_player_achievements,
    parse_player_summary,
    parse_recently_played,
)

log = logging.getLogger(__name__)

_KEY_RE = re.compile(r"key=[^&]+")


def _mask_url(url: str) -> str:
    return _KEY_RE.sub("key=***", url)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429,) or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


class SteamApiClient:
    def __init__(self, *, _transport: httpx.AsyncBaseTransport | None = None) -> None:
        s = get_settings()
        base = s.steam_api_base_url
        if not base.startswith("https://"):
            raise SteamApiError("steam_api_base_url must use HTTPS (SR3)")
        self._key = s.steam_api_key.get_secret_value()
        self._base = base
        self._timeout = httpx.Timeout(
            connect=s.steam_http_timeout_connect_s,
            read=s.steam_http_timeout_read_s,
            write=10.0,
            pool=10.0,
        )
        self._transport = _transport  # injected in tests to skip real SSL init
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "SteamApiClient":
        self._client = httpx.AsyncClient(timeout=self._timeout, transport=self._transport)
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        reraise=True,
    )
    async def _get(self, path: str, params: dict[str, str | int]) -> object:
        assert self._client is not None, "use SteamApiClient as async context manager"
        params = dict(params)
        params["key"] = self._key
        url = f"{self._base}/{path}"
        if not url.startswith("https://"):
            raise SteamApiError("refusing non-HTTPS Steam API request (SR3)")
        log.debug("steam request", extra={"url": _mask_url(str(httpx.URL(url, params=params)))})
        try:
            resp = await self._client.get(url, params=params)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            masked = _mask_url(str(exc.request.url))
            log.warning("steam http error", extra={"status": status, "url": masked})
            raise
        except httpx.TransportError as exc:
            log.warning("steam transport error", extra={"error": type(exc).__name__})
            raise
        try:
            return resp.json()
        except Exception:
            raise SteamApiError("malformed JSON from Steam API") from None

    async def get_owned_games(self, steam_id: int) -> list[OwnedGameRow]:
        payload = await self._get(
            "IPlayerService/GetOwnedGames/v1",
            {"steamid": steam_id, "include_appinfo": 0, "include_played_free_games": 1},
        )
        return parse_owned_games(payload, steam_id)

    async def get_recently_played(self, steam_id: int) -> dict[int, int]:
        payload = await self._get(
            "IPlayerService/GetRecentlyPlayedGames/v1",
            {"steamid": steam_id, "count": 0},
        )
        return parse_recently_played(payload)

    async def get_player_summary(self, steam_id: int) -> PlayerSummaryRow:
        payload = await self._get(
            "ISteamUser/GetPlayerSummaries/v2",
            {"steamids": steam_id},
        )
        return parse_player_summary(payload, steam_id)

    async def get_player_achievements(
        self, steam_id: int, app_id: int
    ) -> list[AchievementRow]:
        """Returns [] when the game has no achievement schema."""
        try:
            payload = await self._get(
                "ISteamUserStats/GetPlayerAchievements/v1",
                {"steamid": steam_id, "appid": app_id, "l": "en"},
            )
        except httpx.HTTPStatusError as exc:
            # 400 = game has no stats endpoint; treat as no achievements
            if exc.response.status_code == 400:
                return []
            raise
        return parse_player_achievements(payload, steam_id, app_id)

    async def get_achievement_percentages(self, app_id: int) -> list[AchievementPctRow]:
        """Global unlock rates — does not require user auth."""
        try:
            payload = await self._get(
                "ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2",
                {"gameid": app_id},
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (400, 403, 404):
                return []
            raise
        return parse_achievement_percentages(payload, app_id)
