"""Bounded PSN adapter. Protocol reference: achievements-app/psn-api (MIT).

Sony does not provide this community integration with a public OAuth client.
The fixed mobile client identifier below is public protocol metadata, not a user secret.
Never log requests, provider bodies, tokens or exceptions from this module.
"""

import re
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict
from urllib.parse import parse_qs, urlsplit

import httpx
import structlog

AUTH = "https://ca.account.sony.com/api/authz/v3/oauth"
API = "https://m.np.playstation.com/api"
REDIRECT = "com.scee.psxandroid.scecompcall://redirect"
CLIENT_ID = "09515159-7237-4370-9b40-3806e67c0891"
CLIENT_AUTH = "Basic MDk1MTUxNTktNzIzNy00MzcwLTliNDAtMzgwNmU2N2MwODkxOnVjUGprYTV0bnRCMktxc1A="
SCOPE = "psn:mobile.v2.core psn:clientapp"
Data = dict[str, Any]  # Provider JSON is validated at the boundary below.
_log = structlog.get_logger("hyperion.psn")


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
    if isinstance(body, dict):
        for name in (
            "access_token",
            "refresh_token",
            "expires_in",
            "refresh_token_expires_in",
            "onlineId",
            "accountId",
            "profile",
            "profiles",
            "error",
        ):
            fields.append(name + ":" + (type(body[name]).__name__ if name in body else "missing"))
        error = body.get("error")
        candidate = error.get("code") if isinstance(error, dict) else body.get("error_code")
        if type(candidate) is int and 0 <= candidate <= 2**32:
            error_code = candidate
    _log.info(
        "psn.provider.response",
        stage=stage,
        http_status=response.status_code,
        response_kind=kind,
        field_types=fields,
        provider_error_code=error_code,
    )


class Tokens(TypedDict):
    access_token: str
    refresh_token: str
    expires_at: str
    refresh_expires_at: str


class PsnError(Exception):
    """Only fixed, user-safe codes cross the provider boundary."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class PsnClient:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        stage = {
            AUTH + "/authorize": "authorize",
            AUTH + "/token": "exchange",
            API + "/userProfile/v1/internal/users/me/profiles": "profile",
            API + "/trophy/v1/users/me/trophySummary": "trophy_summary",
        }.get(url)
        if re.fullmatch(
            re.escape(API) + r"/userProfile/v1/internal/users/[0-9]{1,20}/profiles", url
        ):
            stage = "profile"
        try:
            response = await self.http.request(
                method, url, follow_redirects=False, timeout=20, **kwargs
            )
        except httpx.HTTPError:
            raise PsnError("provider_unavailable") from None
        if stage is not None:
            _connection_diagnostic(response, stage)
        if response.status_code == 429:
            raise PsnError("provider_rate_limited")
        if response.status_code == 401:
            raise PsnError("reauth_required")
        if response.status_code in (403, 404):
            raise PsnError("private_or_unavailable")
        if response.status_code >= 500:
            raise PsnError("provider_unavailable")
        return response

    @staticmethod
    def body(response: httpx.Response) -> Data:
        if response.status_code != 200 or len(response.content) > 8_000_000:
            raise PsnError("malformed_response")
        try:
            body = response.json()
        except ValueError:
            raise PsnError("malformed_response") from None
        if not isinstance(body, dict) or "error" in body:
            raise PsnError("malformed_response")
        return body

    async def authenticate(self, npsso: str) -> Tokens:
        if not re.fullmatch(r"[A-Za-z0-9_-]{64}", npsso):
            raise PsnError("invalid_npsso")
        response = await self.request(
            "GET",
            AUTH + "/authorize",
            params={
                "access_type": "offline",
                "client_id": CLIENT_ID,
                "redirect_uri": REDIRECT,
                "response_type": "code",
                "scope": SCOPE,
            },
            headers={"Cookie": "npsso=" + npsso},
        )
        location = urlsplit(response.headers.get("location", ""))
        if (
            response.status_code not in (302, 303)
            or location.scheme != "com.scee.psxandroid.scecompcall"
            or location.netloc != "redirect"
            or location.path not in ("", "/")
        ):
            raise PsnError("reauth_required")
        code = parse_qs(location.query).get("code", [""])[0]
        if not code or len(code) > 4096:
            raise PsnError("reauth_required")
        return await self.tokens(
            {
                "code": code,
                "redirect_uri": REDIRECT,
                "grant_type": "authorization_code",
                "token_format": "jwt",
            }
        )

    async def refresh(self, refresh_token: str) -> Tokens:
        return await self.tokens(
            {
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
                "token_format": "jwt",
                "scope": SCOPE,
            }
        )

    async def tokens(self, data: dict[str, str]) -> Tokens:
        response = await self.request(
            "POST", AUTH + "/token", data=data, headers={"Authorization": CLIENT_AUTH}
        )
        if response.status_code == 400:
            raise PsnError("reauth_required")
        body = self.body(response)
        if any(
            not isinstance(body.get(k), str) or not body[k]
            for k in ("access_token", "refresh_token")
        ):
            raise PsnError("malformed_response")
        now = datetime.now(UTC)
        try:
            expiry = int(body["expires_in"])
            refresh_expiry = int(body["refresh_token_expires_in"])
            if not 0 < expiry <= 86400 * 365 or not 0 < refresh_expiry <= 86400 * 365:
                raise ValueError
        except (KeyError, ValueError, TypeError):
            raise PsnError("malformed_response") from None
        return {
            "access_token": body["access_token"],
            "refresh_token": body["refresh_token"],
            "expires_at": (now + timedelta(seconds=expiry)).isoformat(),
            "refresh_expires_at": (now + timedelta(seconds=refresh_expiry)).isoformat(),
        }

    async def get(self, token: str, path: str, **params: Any) -> Data:
        if not path.startswith(("/gamelist/", "/trophy/", "/userProfile/")) or ".." in path:
            raise PsnError("malformed_response")
        return self.body(
            await self.request(
                "GET", API + path, params=params, headers={"Authorization": "Bearer " + token}
            )
        )

    async def identity(self, token: str) -> dict[str, str]:
        # Trophy summary supports 'me'; profile lookup requires a numeric account ID.
        # Resolve it from Sony using this credential, never from caller-supplied input.
        summary = await self.get(token, "/trophy/v1/users/me/trophySummary")
        account_id = str(summary.get("accountId", ""))
        if not re.fullmatch(r"[0-9]{1,20}", account_id):
            raise PsnError("malformed_response")
        profile = await self.get(token, f"/userProfile/v1/internal/users/{account_id}/profiles")
        if not profile.get("onlineId"):
            raise PsnError("malformed_response")
        return {"account_id": account_id, "online_id": str(profile["onlineId"])[:128]}


def page_offset(body: Data, offset: int, count: int) -> int | None:
    total, next_offset = body.get("totalItemCount"), body.get("nextOffset")
    if (
        type(total) is not int
        or total < 0
        or count > 100
        or offset > 20_000
        or offset + count > total
    ):
        raise PsnError("malformed_response")
    if next_offset is not None:
        if type(next_offset) is not int or next_offset != offset + count or not count:
            raise PsnError("malformed_response")
        # APIs may supply a next offset on the final page; total remains authoritative.
        return next_offset if next_offset < total else None
    if offset + count >= total:
        return None
    if not count:
        raise PsnError("malformed_response")
    return offset + count


FIELDS = {
    "game": "titleId name category playDuration playCount firstPlayedDateTime lastPlayedDateTime",
    "title": "npCommunicationId npServiceName trophySetVersion trophyTitleName trophyTitlePlatform "
    "hasTrophyGroups definedTrophies earnedTrophies progress hiddenFlag lastUpdatedDateTime",
    "definition": "trophyId trophyType trophyHidden trophyName trophyDetail trophyGroupId "
    "trophyEarnedRate trophyRare trophyProgressTargetValue",
    "earning": "trophyId trophyType earned earnedDateTime trophyEarnedRate trophyRare "
    "trophyProgress trophyProgressRate progress updatedDateTime",
}


def normalize(kind: str, item: Data, namespace: str = "") -> tuple[str, Data]:
    if not isinstance(item, dict):
        raise PsnError("malformed_response")
    data = {k: item[k] for k in FIELDS[kind].split() if k in item}
    integers = {"playCount", "progress", "trophyId", "trophyRare", "trophyProgressRate"}
    booleans = {"hasTrophyGroups", "hiddenFlag", "trophyHidden", "earned"}
    for field, value in list(data.items()):
        if value is None:
            continue
        if field in ("definedTrophies", "earnedTrophies"):
            if not isinstance(value, dict) or any(
                type(v) is not int or v < 0 for v in value.values()
            ):
                raise PsnError("malformed_response")
            data[field] = {
                grade: value[grade]
                for grade in ("bronze", "silver", "gold", "platinum")
                if grade in value
            }
        elif kind == "earning" and field == "progress" and isinstance(value, str):
            # Individual unlocks may report textual progress; title summaries use integers.
            # Preserve the provider representation rather than inventing a percentage.
            if len(value) > 4000:
                raise PsnError("malformed_response")
        elif field in integers:
            if type(value) is not int or value < 0:
                raise PsnError("malformed_response")
        elif field in booleans:
            if type(value) is not bool:
                raise PsnError("malformed_response")
        elif not isinstance(value, str) or len(value) > 4000:
            raise PsnError("malformed_response")
    if kind == "game":
        key = item.get("titleId", "")
        duration = item.get("playDuration")
        match = (
            re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?", duration)
            if isinstance(duration, str)
            else None
        )
        data["playtime_seconds"] = (
            int(
                sum(
                    float(v or 0) * mult
                    for v, mult in zip(match.groups(), (86400, 3600, 60, 1), strict=True)
                )
            )
            if match and any(v is not None for v in match.groups())
            else None
        )
        concept = item.get("concept")
        if isinstance(concept, dict) and str(concept.get("id", "")).isdigit():
            title_ids = concept.get("titleIds")
            if title_ids is None:
                title_ids = []
            if not isinstance(title_ids, list) or any(not isinstance(x, str) for x in title_ids):
                raise PsnError("malformed_response")
            data["concept"] = {
                "id": str(concept["id"]),
                "titleIds": title_ids[:100],
            }
    elif kind == "title":
        service = item.get("npServiceName")
        if service not in ("trophy", "trophy2"):
            service = "trophy2" if item.get("trophyTitlePlatform") == "PS5" else "trophy"
        data["npServiceName"] = service
        title_id = item.get("npCommunicationId", "")
        if not isinstance(title_id, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,80}", title_id):
            raise PsnError("malformed_response")
        key = service + ":" + title_id
    else:
        if type(item.get("trophyId")) is not int or item["trophyId"] < 0 or not namespace:
            raise PsnError("malformed_response")
        key = namespace + ":" + str(item["trophyId"])
        data["title_key"] = namespace
    if not isinstance(key, str) or not key or len(key) > 200:
        raise PsnError("malformed_response")
    return key, data
