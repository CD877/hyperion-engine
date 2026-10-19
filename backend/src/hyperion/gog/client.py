"""Bounded GOG adapter over the public profile pages of a user-linked account.

Protocol reference: Playnite's MIT connectors (``CommonPluginsStores/Gog/GogApi.cs``),
verified 2026-10-19. A public GOG profile exposes, with no credential, per-game playtime
and last session at ``/u/{username}/games/stats?page={n}`` and per-game achievements with
unlock times embedded as ``window.profilesData.achievements`` in the HTML of
``/u/{username}/game/{gameId}``. This is a website, not an API: one request at a time,
a polite interval between requests, and only the user's own linked profile. Never log
requests, page bodies, cookies or exceptions from this module.
"""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any

import httpx
import structlog

BASE = "https://www.gog.com"
USERS = "https://users.gog.com"  # ``/users/{galaxyUserId}``; not needed by the public route.
# Private-profile fallback seam (not implemented): a bearer token derived from the gog.com
# website session against these two endpoints. A second ``Provider`` implementation can
# use them without touching the worker; the public route never calls them.
GAMEPLAY_ACHIEVEMENTS = "https://gameplay.gog.com/clients/{client_id}/users/{user_id}/achievements"
EMBED_OWNED_GAMES = "https://embed.gog.com/user/data/games"
# GOG.com opened on 2008-09-01; nothing can have been played or unlocked before it.
GOG_LAUNCH = datetime(2008, 9, 1, tzinfo=UTC)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MAX_BODY = 8_000_000
MAX_PAGE = 10_000
PRIVATE_HOOK = 'hook-test="isPrivate"'
USER_AGENT = "Hyperion/0.1 (public GOG profile import; one request at a time)"
Data = dict[str, Any]  # Provider JSON is validated at the boundary below.
_log = structlog.get_logger("hyperion.gog")
# The username is the only user input and becomes a URL path segment: strict by design.
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{2,63}")
_NUMERIC = re.compile(r"[0-9]{1,20}")
_ACHIEVEMENT_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,160}")
_UNIX_SECONDS = re.compile(r"-?[0-9]{1,20}")


class GogError(Exception):
    """Only fixed, user-safe codes cross the provider boundary."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _marker(name: str) -> re.Pattern[str]:
    return re.compile(r"window\.profilesData\." + re.escape(name) + r"\s*=\s*")


def _connection_diagnostic(response: httpx.Response, stage: str) -> None:
    """Record only status, body class, fixed field names/types and marker presence."""
    content = response.content
    fields: list[str] = []
    markers: list[str] = []
    if len(content) > MAX_BODY:
        kind = "oversized"
    else:
        text = content.decode("utf-8", errors="replace")
        body: Any = None
        try:
            body = json.loads(text)
            kind = "object" if isinstance(body, dict) else "non_object"
        except ValueError:
            kind = "html" if "<html" in text[:4096].lower() else "non_json"
        if isinstance(body, dict):
            for name in ("_embedded", "page", "pages", "total", "limit"):
                fields.append(
                    name + ":" + (type(body[name]).__name__ if name in body else "missing")
                )
        elif kind == "html":
            for name in ("currentUser", "achievements"):
                markers.append(
                    name + ":" + ("present" if _marker(name).search(text) else "missing")
                )
            markers.append("isPrivate:" + ("present" if PRIVATE_HOOK in text else "missing"))
    _log.info(
        "gog.provider.response",
        stage=stage,
        http_status=response.status_code,
        response_kind=kind,
        field_types=fields,
        page_markers=markers,
    )


def quarantine_unlock_time(raw: Any, observed_at: datetime) -> tuple[str | None, str | None]:
    """Return (normalised UTC ISO timestamp, quarantine reason).

    GOG reports unlock dates as unix seconds and last sessions as ISO strings. A value in
    the future, before GOG existed, at epoch zero, missing or unparseable is stored as
    ``None`` with its reason so it can never feed session inference while the row still
    records the provider's claim.
    """
    if raw is None or raw == "":
        return None, "missing"
    if isinstance(raw, bool):
        return None, "unparseable"
    if isinstance(raw, int | float):
        if raw <= 0:
            return None, "epoch_zero"
        try:
            value = datetime.fromtimestamp(raw, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None, "unparseable"
    elif isinstance(raw, str):
        text = raw.strip()
        if len(text) > 64:
            return None, "unparseable"
        if _UNIX_SECONDS.fullmatch(text):
            return quarantine_unlock_time(int(text), observed_at)
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            value = datetime.fromisoformat(text)
        except ValueError:
            return None, "unparseable"
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        value = value.astimezone(UTC)
    else:
        return None, "unparseable"
    if value <= EPOCH:
        return None, "epoch_zero"
    if value < GOG_LAUNCH:
        return None, "before_gog"
    if value > observed_at + timedelta(minutes=5):
        return None, "future"
    return value.isoformat(), None


def extract_profiles_data(html: Any, name: str) -> Any:
    """Decode the JSON GOG assigns to ``window.profilesData.<name>`` in a profile page.

    Tolerant of surrounding markup and of other assignments on the page; a missing
    marker or undecodable value is a shape change reported as ``malformed_response`` so
    the caller fails the single page, not the sync.
    """
    if not isinstance(html, str) or len(html) > MAX_BODY:
        raise GogError("malformed_response")
    match = _marker(name).search(html)
    if match is None:
        raise GogError("malformed_response")
    try:
        value, _end = json.JSONDecoder().raw_decode(html, match.end())
    except ValueError:
        raise GogError("malformed_response") from None
    return value


def stats_page(body: Any) -> tuple[list[Data], int | None]:
    """Items and the declared page count of a ``/games/stats`` page."""
    if not isinstance(body, dict):
        raise GogError("malformed_response")
    embedded = body.get("_embedded")
    if not isinstance(embedded, dict):
        raise GogError("malformed_response")
    items = embedded.get("items")
    if not isinstance(items, list):
        raise GogError("malformed_response")
    pages = body.get("pages")
    if pages is not None and (type(pages) is not int or pages < 0):
        raise GogError("malformed_response")
    return items, pages


def _text(item: Data, source: str) -> str | None:
    value = item.get(source)
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 4000:
        raise GogError("malformed_response")
    return value


def _count(item: Data, source: str) -> int | None:
    value = item.get(source)
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise GogError("malformed_response")
    return value


def _flag(item: Data, source: str) -> bool | None:
    value = item.get(source)
    if value is None:
        return None
    if type(value) is not bool:
        raise GogError("malformed_response")
    return value


def _identifier(value: Any, pattern: re.Pattern[str]) -> str:
    if type(value) is int and value >= 0:
        value = str(value)
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise GogError("malformed_response")
    return value


def _optional_identifier(value: Any, pattern: re.Pattern[str]) -> str | None:
    if value is None:
        return None
    try:
        return _identifier(value, pattern)
    except GogError:
        return None


def _rarity(value: Any) -> float | None:
    # Rarity is a percentage of players; keep it when well-formed, never depend on it.
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 100:
        return None
    return float(value)


def _own_stats(item: Data, user_id: str) -> Data | None:
    # Stats are keyed by numeric user id; GOG returns an empty array when there are none.
    stats = item.get("stats")
    own = stats.get(user_id) if isinstance(stats, dict) else None
    if own is not None and not isinstance(own, dict):
        raise GogError("malformed_response")
    return own


def normalize(
    kind: str, item: Any, user_id: str, namespace: str = "", *, observed_at: datetime
) -> tuple[str, Data]:
    if not isinstance(item, dict):
        raise GogError("malformed_response")
    if kind == "game":
        game = item.get("game")
        if not isinstance(game, dict):
            raise GogError("malformed_response")
        game_id = _identifier(game.get("id"), _NUMERIC)
        own = _own_stats(item, user_id) or {}
        last_session, reason = quarantine_unlock_time(own.get("lastSession"), observed_at)
        data: Data = {
            "game_id": game_id,
            "title": _text(game, "title"),
            "url": _text(game, "url"),
            "achievement_support": _flag(game, "achievementSupport"),
            "playtime_minutes": _count(own, "playtime"),  # Absent is unknown, never 0.
            "last_session": last_session,
            "last_session_quarantine": reason,
        }
        return game_id, data
    if kind == "achievement":
        if not namespace or not _NUMERIC.fullmatch(namespace):
            raise GogError("malformed_response")
        achievement = item.get("achievement")
        if not isinstance(achievement, dict):
            raise GogError("malformed_response")
        raw_key = achievement.get("achievement_key")
        if raw_key is None:
            raw_key = achievement.get("achievementKey")
        if raw_key is None:
            raw_key = achievement.get("id")
        key = _identifier(raw_key, _ACHIEVEMENT_KEY)
        own_stats = _own_stats(item, user_id)
        if own_stats is None:
            raise GogError("malformed_response")
        unlocked = _flag(own_stats, "isUnlocked")
        if unlocked is None:
            raise GogError("malformed_response")
        unlock_time, reason = quarantine_unlock_time(
            own_stats.get("unlockDate") if unlocked else None, observed_at
        )
        level = achievement.get("rarity_level_slug")
        data = {
            "game_id": namespace,
            "achievement_key": key,
            "achievement_id": _optional_identifier(
                achievement.get("achievement_id"), _ACHIEVEMENT_KEY
            ),
            "name": _text(achievement, "name"),
            "description": _text(achievement, "description"),
            "visible": _flag(achievement, "visible"),
            "unlocked": unlocked,
            "unlock_time": unlock_time,
            "unlock_time_quarantine": reason,
            "rarity_percent": _rarity(achievement.get("rarity")),
            "rarity_level": level if isinstance(level, str) and len(level) <= 64 else None,
        }
        return namespace + ":" + key, data
    raise GogError("malformed_response")


class GogClient:
    """Public-profile provider: ``profile``, ``games`` and ``achievements`` only."""

    def __init__(self, http: httpx.AsyncClient, *, pace_seconds: float = 1.0):
        self.http = http
        self.pace_seconds = pace_seconds
        self._sleep = asyncio.sleep
        self._last_request: float | None = None

    async def _pace(self) -> None:
        # One request at a time per client, with a polite interval: this is a website.
        if self._last_request is not None and self.pace_seconds > 0:
            remaining = self.pace_seconds - (monotonic() - self._last_request)
            if remaining > 0:
                await self._sleep(remaining)

    async def request(
        self,
        url: str,
        *,
        stage: str,
        not_found: str,
        params: dict[str, Any] | None = None,
        accept: str = "text/html",
    ) -> httpx.Response:
        await self._pace()
        # Public reads never ride a website session: drop anything GOG set on a prior page.
        self.http.cookies.clear()
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "en-US,en;q=0.8",
        }
        try:
            response = await self.http.get(
                url, params=params, headers=headers, follow_redirects=True, timeout=20
            )
        except httpx.HTTPError:
            raise GogError("provider_unavailable") from None
        finally:
            self._last_request = monotonic()
        _connection_diagnostic(response, stage)
        if response.status_code == 429:
            raise GogError("provider_rate_limited")
        if response.status_code == 404:
            raise GogError(not_found)
        if response.status_code in (401, 403):
            raise GogError("private_profile")
        if response.status_code >= 500:
            raise GogError("provider_unavailable")
        if response.status_code != 200 or len(response.content) > MAX_BODY:
            raise GogError("malformed_response")
        # A redirect away from the public profile (sign-in page) means it is not public.
        if response.url.host != "www.gog.com" or not response.url.path.startswith("/u/"):
            raise GogError("private_profile")
        return response

    @staticmethod
    def body(response: httpx.Response) -> Data:
        try:
            body = response.json()
        except ValueError:
            raise GogError("malformed_response") from None
        if not isinstance(body, dict):
            raise GogError("malformed_response")
        return body

    async def profile(self, username: str) -> dict[str, str]:
        """Resolve the numeric user id and prove the games stats page is public."""
        username = _identifier(username, USERNAME)
        response = await self.request(
            f"{BASE}/u/{username}", stage="profile", not_found="profile_not_found"
        )
        html = response.text
        if PRIVATE_HOOK in html:
            raise GogError("private_profile")
        try:
            user = extract_profiles_data(html, "currentUser")
        except GogError:
            user = extract_profiles_data(html, "profileUser")
        if not isinstance(user, dict):
            raise GogError("malformed_response")
        user_id = _identifier(user.get("userId"), _NUMERIC)
        name = user.get("username")
        # The page must describe the requested profile, never the viewer.
        if (
            not isinstance(name, str)
            or not USERNAME.fullmatch(name)
            or name.casefold() != username.casefold()
        ):
            raise GogError("malformed_response")
        stats_page(await self.games(username, 1, not_found="private_profile"))
        return {"account_id": user_id, "online_id": name}

    async def games(
        self, username: str, page: int, *, not_found: str = "private_or_unavailable"
    ) -> Data:
        username = _identifier(username, USERNAME)
        if type(page) is not int or not 1 <= page <= MAX_PAGE:
            raise GogError("malformed_response")
        response = await self.request(
            f"{BASE}/u/{username}/games/stats",
            stage="stats",
            not_found=not_found,
            params={"page": page},
            accept="application/json",
        )
        body = self.body(response)
        stats_page(body)
        return body

    async def achievements(self, username: str, game_id: str, user_id: str) -> list[Data]:
        username = _identifier(username, USERNAME)
        game_id = _identifier(game_id, _NUMERIC)
        user_id = _identifier(user_id, _NUMERIC)
        response = await self.request(
            f"{BASE}/u/{username}/game/{game_id}",
            stage="achievements",
            not_found="private_or_unavailable",
            params={"sort": "user_unlock_date", "sort_user_id": user_id},
        )
        entries = extract_profiles_data(response.text, "achievements")
        if not isinstance(entries, list):
            raise GogError("malformed_response")
        return entries
