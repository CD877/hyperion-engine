"""Steam HTTP adapter: sanitized outcomes, bounded retries and shared request budget."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
from redis.exceptions import RedisError
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from hyperion import redis_client
from hyperion.config import get_settings
from hyperion.ingestion.errors import ProviderBlocked, ProviderUnavailable, SteamApiError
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
from hyperion.sync.budget import ProviderBudget

log = logging.getLogger(__name__)
_KEY_RE = re.compile(r"key=[^&]+")


def _mask_url(url: str) -> str:
    return _KEY_RE.sub("key=***", url)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


def retry_after(value: str | None) -> int:
    try:
        delay = int(value or "30")
    except ValueError:
        try:
            delay = int(
                (
                    parsedate_to_datetime(value or "").astimezone(UTC) - datetime.now(UTC)
                ).total_seconds()
            )
        except (TypeError, ValueError, OverflowError):
            delay = 30
    return max(1, min(900, delay))


class SteamApiClient:
    def __init__(
        self,
        *,
        _transport: httpx.AsyncBaseTransport | None = None,
        _budget: ProviderBudget | None = None,
        _now: Callable[[], datetime] | None = None,
    ) -> None:
        settings = get_settings()
        if not settings.steam_api_base_url.startswith("https://"):
            raise SteamApiError("steam_api_base_url must use HTTPS (SR3)")
        self._key = settings.steam_api_key.get_secret_value()
        self._base = settings.steam_api_base_url
        self._timeout = httpx.Timeout(
            connect=settings.steam_http_timeout_connect_s,
            read=settings.steam_http_timeout_read_s,
            write=10.0,
            pool=10.0,
        )
        self._transport = _transport
        self._client: httpx.AsyncClient | None = None
        self._budget = _budget or ProviderBudget()
        self._now = _now or (lambda: datetime.now(UTC))

    async def __aenter__(self) -> SteamApiClient:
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
        await self._budget.acquire()
        params = dict(params, key=self._key)
        url = f"{self._base}/{path}"
        if not url.startswith("https://"):
            raise SteamApiError("refusing non-HTTPS Steam API request (SR3)")
        log.debug("steam request", extra={"url": _mask_url(str(httpx.URL(url, params=params)))})
        try:
            response = await self._client.get(url, params=params)
            if response.status_code == 429:
                await self._budget.cooldown(retry_after(response.headers.get("Retry-After")))
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            log.warning(
                "steam http error",
                extra={"status": exc.response.status_code, "url": _mask_url(str(exc.request.url))},
            )
            if exc.response.status_code in (401, 403):
                raise ProviderBlocked("private_or_unavailable") from None
            raise
        except httpx.TransportError as exc:
            log.warning("steam transport error", extra={"error": type(exc).__name__})
            raise
        try:
            return response.json()
        except ValueError:
            raise SteamApiError("malformed JSON from Steam API") from None

    async def get_owned_games(self, steam_id: int) -> list[OwnedGameRow]:
        return parse_owned_games(
            await self._get(
                "IPlayerService/GetOwnedGames/v1",
                {"steamid": steam_id, "include_appinfo": 1, "include_played_free_games": 1},
            ),
            steam_id,
        )

    async def get_recently_played(self, steam_id: int) -> dict[int, int]:
        return parse_recently_played(
            await self._get(
                "IPlayerService/GetRecentlyPlayedGames/v1", {"steamid": steam_id, "count": 0}
            )
        )

    async def get_player_summary(self, steam_id: int) -> PlayerSummaryRow:
        return parse_player_summary(
            await self._get("ISteamUser/GetPlayerSummaries/v2", {"steamids": steam_id}), steam_id
        )

    async def get_player_achievements(self, steam_id: int, app_id: int) -> list[AchievementRow]:
        try:
            payload = await self._get(
                "ISteamUserStats/GetPlayerAchievements/v1",
                {"steamid": steam_id, "appid": app_id, "l": "en"},
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 400:
                # A 400 alone does not prove no schema. Parse its sanitized outcome.
                try:
                    return parse_player_achievements(exc.response.json(), steam_id, app_id)
                except ValueError:
                    raise SteamApiError("malformed achievement error") from None
            raise
        return parse_player_achievements(payload, steam_id, app_id)

    async def get_achievement_percentages(self, app_id: int) -> list[AchievementPctRow]:
        key = f"hyperion:public:achievement-percentages:v2:{app_id}"
        try:
            redis = redis_client.get_redis()
            cached = await redis.get(key)
            if cached is not None:
                envelope = json.loads(cached)
                captured = datetime.fromisoformat(envelope["observed_at"])
                if captured.utcoffset() is None or captured > self._now():
                    raise ValueError("invalid cached source timestamp")
                parsed = parse_achievement_percentages(envelope["payload"], app_id)
                return [replace(row, observed_at=captured) for row in parsed]
        except (RedisError, OSError):
            raise ProviderUnavailable("provider_unavailable") from None
        except (ValueError, KeyError, TypeError, SteamApiError):
            pass  # invalid public cache is fetched again under shared admission
        try:
            payload = await self._get(
                "ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2", {"gameid": app_id}
            )
            parsed = parse_achievement_percentages(payload, app_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (400, 404):
                raise
            parsed = []
        captured = self._now()
        public_payload = {
            "achievementpercentages": {
                "achievements": [{"name": row.api_name, "percent": row.percent} for row in parsed]
            }
        }
        try:
            await redis.set(
                key,
                json.dumps({"observed_at": captured.isoformat(), "payload": public_payload}),
                ex=7 * 24 * 3600,
            )
        except (RedisError, OSError):
            raise ProviderUnavailable("provider_unavailable") from None
        return [replace(row, observed_at=captured) for row in parsed]

    async def get_catalog_tags(self, app_id: int) -> dict[str, int]:
        """Public metadata for an owned app: SteamSpy tags, else the Steam store's genres and
        play modes, else {} when no provider has any. The same providers and order as
        `python -m hyperion.catalog enrich-minimal`; a provider error raises for retry."""
        # Reuse the existing public adapters with the same shared start budget.
        from hyperion.catalog.enrich_minimal import _fetch_store_tags
        from hyperion.catalog.tag_details import NoPublicTags, _fetch_tags

        assert self._client is not None
        try:
            tags = await _fetch_tags(self._client, app_id)
        except NoPublicTags:
            tags = {}
        return tags or await _fetch_store_tags(self._client, app_id)
