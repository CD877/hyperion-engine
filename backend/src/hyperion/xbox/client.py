"""Bounded Xbox Live adapter: Microsoft OAuth -> XBL user token -> XSTS -> Xbox APIs.

Protocol reference: OpenXbox/xbox-webapi-python (MIT). Hyperion registers its own
Entra application ("Personal Microsoft accounts only", scopes XboxLive.signin and
XboxLive.offline_access) and holds the client secret server-side. Only renewable
material leaves this module, sealed by the service. Never log requests, provider
bodies, tokens, claims or exceptions from this module.
"""

import re
from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict
from urllib.parse import quote

import httpx
import structlog

from hyperion.config import get_settings

AUTHORIZE = "https://login.live.com/oauth20_authorize.srf"
TOKEN = "https://login.live.com/oauth20_token.srf"
USER_AUTH = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTH = "https://xsts.auth.xboxlive.com/xsts/authorize"
ACHIEVEMENTS = "https://achievements.xboxlive.com"
PROFILE = "https://profile.xboxlive.com"
USERSTATS = "https://userstats.xboxlive.com/batch"
SCOPE = "XboxLive.signin XboxLive.offline_access"
PAGE_SIZE = 100
# Xbox Live on Xbox 360 launched on 2005-11-22; nothing can have unlocked before it.
XBOX_LIVE_LAUNCH = datetime(2005, 11, 22, tzinfo=UTC)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# Microsoft personal-account refresh tokens expire after 90 days of inactivity.
REFRESH_LIFETIME = timedelta(days=90)
Data = dict[str, Any]  # Provider JSON is validated at the boundary below.
_log = structlog.get_logger("hyperion.xbox")
_XUID = re.compile(r"[0-9]{1,20}")
_SCID = re.compile(r"[A-Za-z0-9-]{1,64}")
# Classic gamertags (letters, digits, single spaces, up to 15) plus the optional #suffix
# that modern gamertags carry; nothing that could change the lookup path.
GAMERTAG = re.compile(r"(?=.*[A-Za-z0-9])[A-Za-z0-9](?:[A-Za-z0-9 ]{0,14})(?:#[0-9]{1,4})?")
# Fixed OAuth 2.0 / Microsoft error enums that are safe to log; anything else is "other".
_OAUTH_ERRORS = frozenset(
    {
        "invalid_request",
        "invalid_client",
        "invalid_grant",
        "unauthorized_client",
        "unsupported_grant_type",
        "invalid_scope",
        "invalid_resource",
        "access_denied",
        "consent_required",
        "interaction_required",
        "login_required",
        "temporarily_unavailable",
        "server_error",
    }
)
_AADSTS = re.compile(r"\bAADSTS([0-9]{4,7})\b")


def _connection_diagnostic(response: httpx.Response, stage: str) -> None:
    """Record only fixed field names/types and numeric status, never response values."""
    body: Any = None
    kind = "oversized"
    if len(response.content) <= 8_000_000:
        try:
            body = response.json()
            kind = "object" if isinstance(body, dict) else "non_object"
        except ValueError:
            kind = "non_json"
    fields = []
    error_code = None
    oauth_error: str | None = None
    aadsts_code: int | None = None
    if isinstance(body, dict):
        for name in (
            "access_token",
            "refresh_token",
            "expires_in",
            "Token",
            "NotAfter",
            "DisplayClaims",
            "XErr",
            "error",
        ):
            fields.append(name + ":" + (type(body[name]).__name__ if name in body else "missing"))
        candidate = body.get("XErr")
        if type(candidate) is int and 0 <= candidate <= 2**32:
            error_code = candidate
        raw_error = body.get("error")
        if isinstance(raw_error, str):
            oauth_error = raw_error if raw_error in _OAUTH_ERRORS else "other"
        description = body.get("error_description")
        if isinstance(description, str):
            found = _AADSTS.search(description[:2000])
            aadsts_code = int(found.group(1)) if found else None
    _log.info(
        "xbox.provider.response",
        stage=stage,
        http_status=response.status_code,
        response_kind=kind,
        field_types=fields,
        provider_error_code=error_code,
        oauth_error=oauth_error,
        aadsts_code=aadsts_code,
    )


class Tokens(TypedDict):
    access_token: str  # Full "XBL3.0 x=<uhs>;<xsts>" authorization value.
    refresh_token: str  # Microsoft refresh token; rotated on every refresh.
    expires_at: str
    refresh_expires_at: str


class XboxError(Exception):
    """Only fixed, user-safe codes cross the provider boundary."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


# XSTS denial codes (documented by the xbox-webapi community); anything else is reauth.
_XERR_CODES = {
    2148916233: "xbox_profile_required",  # No Xbox profile on this Microsoft account.
    2148916238: "xbox_adult_account_required",  # Child account needs family consent.
    2148916227: "xbox_profile_unavailable",  # Banned.
    2148916235: "xbox_profile_unavailable",  # Xbox Live unavailable in this country.
    2148916236: "xbox_profile_unavailable",  # Adult verification required (region).
    2148916237: "xbox_profile_unavailable",  # Adult verification required (region).
}


def quarantine_unlock_time(raw: Any, observed_at: datetime) -> tuple[str | None, str | None]:
    """Return (normalised UTC ISO timestamp, quarantine reason).

    Xbox network-wide unlock timestamps are known to be corrupt at times (epoch zero,
    .NET minimum dates, future dates). A quarantined value is stored as ``None`` with
    its reason so it can never feed session inference while the row still records the
    provider's claim of an unlock.
    """
    if raw is None or raw == "":
        return None, "missing"
    if not isinstance(raw, str) or len(raw) > 64:
        return None, "unparseable"
    text = re.sub(r"(\.\d{6})\d+", r"\1", raw.strip())  # .NET emits 7 fractional digits.
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None, "unparseable"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    value = value.astimezone(UTC)
    if value <= EPOCH:
        return None, "epoch_zero"
    if value < XBOX_LIVE_LAUNCH:
        return None, "before_xbox_live"
    if value > observed_at + timedelta(minutes=5):
        return None, "future"
    return value.isoformat(), None


def _text(item: Data, source: str) -> str | None:
    value = item.get(source)
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 4000:
        raise XboxError("malformed_response")
    return value


def _count(item: Data, source: str) -> int | None:
    value = item.get(source)
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise XboxError("malformed_response")
    return value


def _flag(item: Data, source: str) -> bool | None:
    value = item.get(source)
    if value is None:
        return None
    if type(value) is not bool:
        raise XboxError("malformed_response")
    return value


def _identifier(value: Any, pattern: re.Pattern[str]) -> str:
    if type(value) is int and value >= 0:
        value = str(value)
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise XboxError("malformed_response")
    return value


def _rarity(value: Any) -> dict[str, Any] | None:
    # Rarity fields are unverified on Xbox; keep them when well-formed, never depend on them.
    if not isinstance(value, dict):
        return None
    category = value.get("currentCategory")
    percentage = value.get("currentPercentage")
    if (
        isinstance(percentage, bool)
        or not isinstance(percentage, int | float)
        or not 0 <= percentage <= 100
    ):
        percentage = None
    return {
        "category": category if isinstance(category, str) and len(category) <= 64 else None,
        "percentage": percentage,
    }


def _gamerscore(item: Data) -> int | None:
    if "gamerscore" in item:  # v1 (Xbox 360) shape
        return _count(item, "gamerscore")
    rewards = item.get("rewards")
    if rewards is None:
        return None
    if not isinstance(rewards, list):
        raise XboxError("malformed_response")
    for reward in rewards:
        if not isinstance(reward, dict):
            raise XboxError("malformed_response")
        if reward.get("type") != "Gamerscore":
            continue
        value = reward.get("value")
        if isinstance(value, str) and value.isdigit():
            return int(value)
        if type(value) is int and value >= 0:
            return value
        raise XboxError("malformed_response")
    return None


# Xbox 360 title types as the contract-version-1 history reports them: retail disc, Arcade
# (digital) and application. Anything else stays unknown rather than guessed.
_LEGACY_TITLE_TYPES = {1: "Game", 3: "DGame", 5: "App"}


def _is_legacy_title(item: Data) -> bool:
    """Contract version 1 lists ``platforms`` and an integer ``titleType``; version 2 never does."""
    return isinstance(item.get("platforms"), list) or type(item.get("titleType")) is int


def _legacy_title(item: Data, title_id: str, observed_at: datetime) -> Data:
    """An Xbox 360 history row (contract version 1) in the modern row's vocabulary.

    These titles come only from the legacy history, so ``platform`` is ``Xbox360`` by
    construction. No ``serviceConfigId`` or ``lastUnlock`` exists: MinutesPlayed can never
    be asked for them, and ``lastPlayed`` is kept apart because the service stamps whole
    batches of titles with one identical moment, so it is not evidence of play.
    """
    title_type = item.get("titleType")
    if title_type is not None and type(title_type) is not int:
        raise XboxError("malformed_response")
    platforms = item.get("platforms")
    if platforms is not None and (
        not isinstance(platforms, list)
        or len(platforms) > 8
        or any(type(p) is not int for p in platforms)
    ):
        raise XboxError("malformed_response")
    last_played, played_reason = quarantine_unlock_time(item.get("lastPlayed"), observed_at)
    return {
        "title_id": title_id,
        "service_config_id": None,
        "name": _text(item, "name"),
        "platform": "Xbox360",
        "title_type": _LEGACY_TITLE_TYPES.get(title_type) if title_type is not None else None,
        "legacy_title_type": title_type,
        "legacy_platforms": platforms,
        "earned_achievements": _count(item, "currentAchievements"),
        "total_achievements": _count(item, "totalAchievements"),
        "current_gamerscore": _count(item, "currentGamerscore"),
        "max_gamerscore": _count(item, "totalGamerscore"),
        "last_unlock": None,
        "last_unlock_quarantine": "missing",
        "last_played": last_played,
        "last_played_quarantine": played_reason,
    }


_ACHIEVEMENT_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")


def earned_entries(items: Any) -> dict[str, str | None]:
    """Earned Xbox 360 achievements from the contract-1 user list: id -> raw unlock time.

    Contract-1 ``titleachievements`` lists a title's definitions and never says what this
    player earned; the user ``achievements`` list under contract 1 carries only earned rows
    with ``unlocked`` and ``timeUnlocked``. A row must say ``unlocked`` either way (a row
    without the flag is malformed, so a list of bare definitions can never count as earned);
    ``unlocked: false`` is not counted, and a missing or non-text time stays ``None``
    (quarantined later), never invented.
    """
    if not isinstance(items, list):
        raise XboxError("malformed_response")
    entries: dict[str, str | None] = {}
    for item in items:
        if not isinstance(item, dict):
            raise XboxError("malformed_response")
        achievement_id = _identifier(item.get("id"), _ACHIEVEMENT_ID)
        unlocked = _flag(item, "unlocked")
        if unlocked is None:
            raise XboxError("malformed_response")
        if not unlocked:
            continue
        raw = item.get("timeUnlocked")
        entries[achievement_id] = raw if isinstance(raw, str) and len(raw) <= 64 else None
    return entries


def merge_earned(item: Data, earned: Mapping[str, str | None]) -> Data:
    """One Xbox 360 definition with this player's earned state and time applied.

    Earned state comes only from ``earned``: a definition without an earned entry is
    reported as not unlocked whatever the definitions list says.
    """
    if not isinstance(item, dict):
        raise XboxError("malformed_response")
    achievement_id = _identifier(item.get("id"), _ACHIEVEMENT_ID)
    if achievement_id in earned:
        return {**item, "unlocked": True, "timeUnlocked": earned[achievement_id]}
    return {**item, "unlocked": False, "timeUnlocked": None}


def normalize(
    kind: str, item: Data, namespace: str = "", *, observed_at: datetime
) -> tuple[str, Data]:
    if not isinstance(item, dict):
        raise XboxError("malformed_response")
    if kind == "title":
        title_id = _identifier(item.get("titleId"), _XUID)
        if _is_legacy_title(item):
            return title_id, _legacy_title(item, title_id, observed_at)
        last_unlock, reason = quarantine_unlock_time(item.get("lastUnlock"), observed_at)
        data: Data = {
            "title_id": title_id,
            "service_config_id": _text(item, "serviceConfigId"),
            "name": _text(item, "name"),
            "platform": _text(item, "platform"),
            "title_type": _text(item, "titleType"),
            "earned_achievements": _count(item, "earnedAchievements"),
            "current_gamerscore": _count(item, "currentGamerscore"),
            "max_gamerscore": _count(item, "maxGamerscore"),
            "last_unlock": last_unlock,
            "last_unlock_quarantine": reason,
        }
        return title_id, data
    if kind == "achievement":
        if not namespace or not _XUID.fullmatch(namespace):
            raise XboxError("malformed_response")
        achievement_id = _identifier(item.get("id"), _ACHIEVEMENT_ID)
        state = item.get("progressState")
        if state is None:  # v1 (Xbox 360) shape
            unlocked = _flag(item, "unlocked")
            if unlocked is None:
                raise XboxError("malformed_response")
            state = "Achieved" if unlocked else "NotStarted"
            raw_time = item.get("timeUnlocked")
        else:
            if not isinstance(state, str) or len(state) > 64:
                raise XboxError("malformed_response")
            progression = item.get("progression")
            if progression is not None and not isinstance(progression, dict):
                raise XboxError("malformed_response")
            raw_time = progression.get("timeUnlocked") if progression else None
        time_unlocked, reason = quarantine_unlock_time(raw_time, observed_at)
        data = {
            "title_id": namespace,
            "achievement_id": achievement_id,
            "service_config_id": _text(item, "serviceConfigId"),
            "name": _text(item, "name"),
            "description": _text(item, "description"),
            "locked_description": _text(item, "lockedDescription"),
            "is_secret": _flag(item, "isSecret"),
            "progress_state": state,
            "unlocked": state == "Achieved",
            "time_unlocked": time_unlocked,
            "time_unlocked_quarantine": reason,
            "gamerscore": _gamerscore(item),
            "rarity": _rarity(item.get("rarity")),
        }
        return namespace + ":" + achievement_id, data
    raise XboxError("malformed_response")


def page_token(body: Data, previous: str) -> str | None:
    paging = body.get("pagingInfo")
    if paging is None:
        return None
    if not isinstance(paging, dict):
        raise XboxError("malformed_response")
    total = paging.get("totalRecords")
    if total is not None and (type(total) is not int or total < 0):
        raise XboxError("malformed_response")
    token = paging.get("continuationToken")
    if token is None:
        return None
    # A repeated continuation token can only loop; refuse it rather than spin.
    if not isinstance(token, str) or not token or len(token) > 4096 or token == previous:
        raise XboxError("malformed_response")
    return token


def minutes_played(body: Data) -> dict[str, int | None]:
    """Map service config ID -> MinutesPlayed. Absent or unreadable means unknown, never 0."""
    collection = body.get("statlistscollection")
    if collection is None:
        return {}
    if not isinstance(collection, list):
        raise XboxError("malformed_response")
    result: dict[str, int | None] = {}
    for entry in collection:
        if not isinstance(entry, dict):
            raise XboxError("malformed_response")
        stats = entry.get("stats")
        if not isinstance(stats, list):
            continue
        for stat in stats:
            if not isinstance(stat, dict) or stat.get("name") != "MinutesPlayed":
                continue
            scid = stat.get("scid")
            if not isinstance(scid, str) or not _SCID.fullmatch(scid):
                continue
            value = stat.get("value")
            if isinstance(value, str) and value.isdigit():
                result[scid] = int(value)
            elif type(value) is int and value >= 0:
                result[scid] = value
            else:
                result[scid] = None
    return result


class XboxClient:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    @staticmethod
    def _app() -> tuple[str, str, str]:
        settings = get_settings()
        client_id = settings.xbox_client_id.get_secret_value()
        client_secret = settings.xbox_client_secret.get_secret_value()
        if not client_id or not client_secret:
            raise XboxError("connector_not_configured")
        return client_id, client_secret, settings.xbox_redirect_uri

    @classmethod
    def authorize_url(cls, state: str) -> str:
        client_id, _, redirect_uri = cls._app()
        return str(
            httpx.URL(
                AUTHORIZE,
                params={
                    "client_id": client_id,
                    "response_type": "code",
                    "redirect_uri": redirect_uri,
                    "scope": SCOPE,
                    "state": state,
                },
            )
        )

    async def request(
        self,
        method: str,
        url: str,
        *,
        stage: str | None = None,
        tolerate: tuple[int, ...] = (),
        **kwargs: Any,
    ) -> httpx.Response:
        try:
            response = await self.http.request(
                method, url, follow_redirects=False, timeout=20, **kwargs
            )
        except httpx.HTTPError:
            raise XboxError("provider_unavailable") from None
        if stage is not None:
            _connection_diagnostic(response, stage)
        if response.status_code in tolerate:
            return response
        if response.status_code == 429:
            raise XboxError("provider_rate_limited")
        if response.status_code == 401:
            raise XboxError("reauth_required")
        if response.status_code in (403, 404):
            raise XboxError("private_or_unavailable")
        if response.status_code >= 500:
            raise XboxError("provider_unavailable")
        return response

    @staticmethod
    def body(response: httpx.Response) -> Data:
        if response.status_code != 200 or len(response.content) > 8_000_000:
            raise XboxError("malformed_response")
        try:
            body = response.json()
        except ValueError:
            raise XboxError("malformed_response") from None
        if not isinstance(body, dict) or "error" in body:
            raise XboxError("malformed_response")
        return body

    async def exchange(self, code: str) -> tuple[Tokens, dict[str, str]]:
        if not isinstance(code, str) or not code or len(code) > 4096:
            raise XboxError("reauth_required")
        client_id, client_secret, redirect_uri = self._app()
        microsoft = await self._microsoft(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "scope": SCOPE,
            }
        )
        return await self._xbox_session(microsoft)

    async def refresh(self, refresh_token: str) -> Tokens:
        client_id, client_secret, _ = self._app()
        microsoft = await self._microsoft(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "scope": SCOPE,
            }
        )
        if not microsoft.get("refresh_token"):
            microsoft["refresh_token"] = refresh_token
        tokens, _ = await self._xbox_session(microsoft)
        return tokens

    async def _microsoft(self, data: dict[str, str]) -> Data:
        response = await self.request("POST", TOKEN, stage="exchange", data=data)
        if response.status_code == 400:
            raise XboxError("reauth_required")
        body = self.body(response)
        if not isinstance(body.get("access_token"), str) or not body["access_token"]:
            raise XboxError("malformed_response")
        refresh = body.get("refresh_token")
        if refresh is not None and (not isinstance(refresh, str) or not refresh):
            raise XboxError("malformed_response")
        return body

    async def _xbox_session(self, microsoft: Data) -> tuple[Tokens, dict[str, str]]:
        if not isinstance(microsoft.get("refresh_token"), str) or not microsoft["refresh_token"]:
            raise XboxError("reauth_required")
        headers = {"x-xbl-contract-version": "1"}
        user = self.body(
            await self.request(
                "POST",
                USER_AUTH,
                stage="user_auth",
                headers=headers,
                json={
                    "RelyingParty": "http://auth.xboxlive.com",
                    "TokenType": "JWT",
                    "Properties": {
                        "AuthMethod": "RPS",
                        "SiteName": "user.auth.xboxlive.com",
                        # Self-registered (non-Xbox-app) clients must prefix the ticket.
                        "RpsTicket": "d=" + microsoft["access_token"],
                    },
                },
            )
        )
        user_token = user.get("Token")
        if not isinstance(user_token, str) or not user_token:
            raise XboxError("malformed_response")
        response = await self.request(
            "POST",
            XSTS_AUTH,
            stage="xsts",
            tolerate=(401,),
            headers=headers,
            json={
                "RelyingParty": "http://xboxlive.com",
                "TokenType": "JWT",
                "Properties": {"UserTokens": [user_token], "SandboxId": "RETAIL"},
            },
        )
        if response.status_code == 401:
            denial: Any = None
            with suppress(ValueError):
                denial = response.json()
            xerr = denial.get("XErr") if isinstance(denial, dict) else None
            if isinstance(xerr, int) and xerr in _XERR_CODES:
                raise XboxError(_XERR_CODES[xerr])
            raise XboxError("reauth_required")
        xsts = self.body(response)
        token = xsts.get("Token")
        claims = xsts.get("DisplayClaims")
        xui = claims.get("xui") if isinstance(claims, dict) else None
        first = xui[0] if isinstance(xui, list) and xui and isinstance(xui[0], dict) else None
        if not isinstance(token, str) or not token or first is None:
            raise XboxError("malformed_response")
        user_hash, xuid, gamertag = first.get("uhs"), first.get("xid"), first.get("gtg")
        if (
            not isinstance(user_hash, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", user_hash)
            or not isinstance(xuid, str)
            or not _XUID.fullmatch(xuid)
            or not isinstance(gamertag, str)
            or not gamertag
        ):
            raise XboxError("malformed_response")
        now = datetime.now(UTC)
        expires, reason = quarantine_unlock_time(xsts.get("NotAfter"), now + timedelta(days=7))
        expires_at = datetime.fromisoformat(expires) if expires and reason is None else None
        if expires_at is None or expires_at <= now:
            expires_at = now + timedelta(hours=1)
        tokens: Tokens = {
            "access_token": f"XBL3.0 x={user_hash};{token}",
            "refresh_token": microsoft["refresh_token"],
            "expires_at": expires_at.isoformat(),
            "refresh_expires_at": (now + REFRESH_LIFETIME).isoformat(),
        }
        return tokens, {"account_id": xuid, "online_id": gamertag[:128]}

    @staticmethod
    def _headers(token: str, contract: str) -> dict[str, str]:
        return {
            "Authorization": token,
            "x-xbl-contract-version": contract,
            "Accept-Language": "en-US",
        }

    async def titles(
        self, token: str, xuid: str, continuation: str | None, *, legacy: bool = False
    ) -> Data:
        """Title history. Contract version 2 lists Xbox One and later titles only; the Xbox
        360 history is the same path under contract version 1 (``legacy``), with its own
        item shape and its own paging."""
        xuid = _identifier(xuid, _XUID)
        params: dict[str, Any] = {"maxItems": PAGE_SIZE}
        if continuation:
            params["continuationToken"] = continuation
        return self.body(
            await self.request(
                "GET",
                f"{ACHIEVEMENTS}/users/xuid({xuid})/history/titles",
                params=params,
                headers=self._headers(token, "1" if legacy else "2"),
            )
        )

    async def achievements(
        self, token: str, xuid: str, title_id: str, *, legacy: bool, continuation: str | None
    ) -> Data:
        xuid = _identifier(xuid, _XUID)
        title_id = _identifier(title_id, _XUID)
        params: dict[str, Any] = {"titleId": title_id, "maxItems": PAGE_SIZE}
        if continuation:
            params["continuationToken"] = continuation
        path = "titleachievements" if legacy else "achievements"
        return self.body(
            await self.request(
                "GET",
                f"{ACHIEVEMENTS}/users/xuid({xuid})/{path}",
                params=params,
                headers=self._headers(token, "1" if legacy else "2"),
            )
        )

    async def earned_achievements(
        self, token: str, xuid: str, title_id: str, continuation: str | None
    ) -> Data:
        """This player's earned Xbox 360 achievements for one title (contract version 1).

        Same path as the modern list, but under contract 1 it returns only earned rows with
        ``unlocked`` and ``timeUnlocked``; ``titleachievements`` supplies the definitions.
        """
        xuid = _identifier(xuid, _XUID)
        title_id = _identifier(title_id, _XUID)
        params: dict[str, Any] = {"titleId": title_id, "maxItems": PAGE_SIZE}
        if continuation:
            params["continuationToken"] = continuation
        return self.body(
            await self.request(
                "GET",
                f"{ACHIEVEMENTS}/users/xuid({xuid})/achievements",
                params=params,
                headers=self._headers(token, "1"),
            )
        )

    async def gamertag(self, token: str, gamertag: str) -> dict[str, str]:
        """Resolve a public gamertag to its XUID with Hyperion's reader token.

        Only the numeric XUID and the gamertag Xbox reports back are returned; the
        caller never trusts the typed value as the identity.
        """
        if not isinstance(gamertag, str) or not GAMERTAG.fullmatch(gamertag):
            raise XboxError("invalid_gamertag")
        response = await self.request(
            "GET",
            f"{PROFILE}/users/gt({quote(gamertag, safe='')})/profile/settings",
            tolerate=(404,),
            params={"settings": "Gamertag"},
            headers=self._headers(token, "2"),
        )
        if response.status_code == 404:
            raise XboxError("gamertag_not_found")
        body = self.body(response)
        users = body.get("profileUsers")
        first = (
            users[0] if isinstance(users, list) and users and isinstance(users[0], dict) else None
        )
        if first is None:
            raise XboxError("malformed_response")
        xuid = first.get("id")
        settings = first.get("settings")
        reported = (
            next(
                (
                    s.get("value")
                    for s in settings
                    if isinstance(s, dict) and s.get("id") == "Gamertag"
                ),
                None,
            )
            if isinstance(settings, list)
            else None
        )
        if (
            not isinstance(xuid, str)
            or not _XUID.fullmatch(xuid)
            or not isinstance(reported, str)
            or not reported
            or len(reported) > 128
        ):
            raise XboxError("malformed_response")
        return {"account_id": xuid, "online_id": reported}

    async def stats(self, token: str, xuid: str, scids: list[str]) -> Data:
        xuid = _identifier(xuid, _XUID)
        if not scids or len(scids) > PAGE_SIZE:
            raise XboxError("malformed_response")
        scids = [_identifier(scid, _SCID) for scid in scids]
        return self.body(
            await self.request(
                "POST",
                USERSTATS,
                headers=self._headers(token, "2"),
                json={
                    "arrangebyfield": "xuid",
                    "xuids": [xuid],
                    "groups": [],
                    "stats": [{"name": "MinutesPlayed", "scid": scid} for scid in scids],
                },
            )
        )
