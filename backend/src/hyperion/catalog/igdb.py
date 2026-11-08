"""IGDB (Twitch app) HTTP client.

Maps store-specific UIDs (Steam app_ids, PSN concept IDs, etc.) onto IGDB's
canonical cross-platform game IDs. The IGDB game ID is the join key that
future PSN / Xbox / GOG ingestion will use to dedupe a player's ownership
across stores.

Auth is Twitch OAuth client-credentials (IGDB is owned by Twitch). Bearer
tokens last ~60 days; this client refreshes proactively when within 1 day
of expiry, or reactively on a 401. Tokens are in-memory only — re-acquiring
on process start is cheap.

Rate limit: IGDB allows 4 req/sec. Each batched lookup covers up to 250
UIDs, so a 19k-row backfill takes <1 minute.

Reference: https://api-docs.igdb.com/#external-game
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

log = logging.getLogger(__name__)

_TWITCH_OAUTH_URL = "https://id.twitch.tv/oauth2/token"
_IGDB_BASE = "https://api.igdb.com/v4"

# IGDB external_games.category values for the platforms Hyperion cares about.
# Full list: https://api-docs.igdb.com/#external-game-enums
CATEGORY_STEAM = 1
CATEGORY_GOG = 5
CATEGORY_MICROSOFT = 11  # Xbox / Microsoft Store
CATEGORY_EPIC = 26
CATEGORY_PLAYSTATION = 36  # PlayStation Store (PSN)

# IGDB caps results at 500 per query; batch of 250 gives 2× headroom for
# the (rare) case where a UID has multiple external_games rows.
_MAX_BATCH = 250
_QUERY_LIMIT = 500

# Polite delay between batches — keeps us under IGDB's 4 req/s limit.
_REQUEST_DELAY_S = 0.3

# Refresh the token if its remaining lifetime is below this threshold.
_TOKEN_REFRESH_BUFFER_S = 86_400  # 1 day

# /games fields for console title resolution. On Game, `category` is deprecated in favour
# of `game_type` (same enum values); on External Game, `category` is deprecated in favour
# of `external_game_source`. Both are requested and the new one is read first.
GAME_SEARCH_FIELDS = (
    "name,url,alternative_names.name,game_type,category,platforms,first_release_date,"
    "genres.name,themes.name,player_perspectives.name,game_modes.name,keywords.name,"
    "external_games.external_game_source,external_games.category,external_games.uid"
)
_EXTERNAL_SOURCE_STEAM = 1


@dataclass(frozen=True)
class IGDBExternalMatch:
    """A resolved mapping from a store UID to IGDB's canonical game record."""

    igdb_game_id: int
    igdb_external_game_id: int


@dataclass(frozen=True)
class IGDBGameRecord:
    """One /games candidate: the identity fields acceptance reads and the public
    attributes the tag map reads. Nothing here is account data."""

    game_id: int
    name: str
    url: str
    alternative_names: tuple[str, ...]
    game_type: int | None  # game_type id, else deprecated category, else None
    platforms: tuple[int, ...]
    first_release_year: int | None
    genres: tuple[str, ...]
    themes: tuple[str, ...]
    player_perspectives: tuple[str, ...]
    game_modes: tuple[str, ...]
    keywords: tuple[str, ...]
    # This record's own Steam uids (external_game_source == 1, else category == 1); a
    # different edition's uid is never copied onto it.
    steam_uids: tuple[str, ...]


def _escape_search_term(name: str) -> str:
    """Make ``name`` safe inside an APICalypse string literal: backslash and quote escaped,
    control characters (newlines included) turned into spaces."""
    cleaned = "".join(" " if ord(c) < 32 or ord(c) == 127 else c for c in name)
    return cleaned.replace("\\", "\\\\").replace('"', '\\"')


def build_game_search_query(name: str, platform_ids: Sequence[int], *, limit: int) -> str:
    """APICalypse body for /games: a name search restricted to the given platforms. The
    platform filter is never dropped, so an empty list is refused."""
    platforms = [int(p) for p in platform_ids]
    if not platforms:
        raise ValueError("a /games search needs at least one platform id")
    where = ",".join(str(p) for p in platforms)
    return (
        f'search "{_escape_search_term(name)}";'
        f" fields {GAME_SEARCH_FIELDS};"
        f" where platforms = ({where});"
        f" limit {limit};"
    )


def _named(values: object) -> tuple[str, ...]:
    """Names from an expanded IGDB list (``[{"name": ...}]``); anything else is skipped."""
    if not isinstance(values, list):
        return ()
    return tuple(
        item["name"]
        for item in values
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    )


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _steam_uids(external_games: object) -> tuple[str, ...]:
    if not isinstance(external_games, list):
        return ()
    uids: list[str] = []
    for item in external_games:
        if not isinstance(item, dict) or not isinstance(item.get("uid"), str):
            continue
        source = _int(item.get("external_game_source"))
        if source is None:
            source = _int(item.get("category"))
        if source == _EXTERNAL_SOURCE_STEAM:
            uids.append(item["uid"])
    return tuple(uids)


def _record(row: dict[str, object]) -> IGDBGameRecord | None:
    game_id = _int(row.get("id"))
    name = row.get("name")
    if game_id is None or not isinstance(name, str):
        return None
    game_type = _int(row.get("game_type"))
    if game_type is None:
        game_type = _int(row.get("category"))
    released = row.get("first_release_date")
    year = None
    if isinstance(released, (int, float)) and not isinstance(released, bool):
        try:
            year = datetime.fromtimestamp(released, UTC).year
        except (OverflowError, OSError, ValueError):
            year = None
    platforms = row.get("platforms")
    url = row.get("url")
    return IGDBGameRecord(
        game_id=game_id,
        name=name,
        url=url if isinstance(url, str) else "",
        alternative_names=_named(row.get("alternative_names")),
        game_type=game_type,
        platforms=tuple(p for p in (_int(x) for x in platforms) if p is not None)
        if isinstance(platforms, list)
        else (),
        first_release_year=year,
        genres=_named(row.get("genres")),
        themes=_named(row.get("themes")),
        player_perspectives=_named(row.get("player_perspectives")),
        game_modes=_named(row.get("game_modes")),
        keywords=_named(row.get("keywords")),
        steam_uids=_steam_uids(row.get("external_games")),
    )


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        # 401 is handled separately (token refresh + retry once); not retried here.
        return exc.response.status_code in (429,) or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


class IGDBClient:
    """Async client for IGDB lookups via Twitch OAuth.

    Tests inject responses via `_transport=httpx.MockTransport(...)`.
    """

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        *,
        timeout_s: float = 30.0,
        request_delay_s: float = _REQUEST_DELAY_S,
        _transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not client_id or not client_secret:
            raise ValueError(
                "IGDB_CLIENT_ID and IGDB_CLIENT_SECRET must be set "
                "(register a Twitch app at https://dev.twitch.tv/console/apps)"
            )
        self._client_id = client_id
        self._client_secret = client_secret
        self._delay = request_delay_s
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_s),
            transport=_transport,
        )
        self._token: str | None = None
        self._token_expires_at: float = 0.0  # wall-clock seconds via time.time()

    async def __aenter__(self) -> IGDBClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._client.aclose()

    async def _ensure_token(self) -> str:
        """Return a valid bearer token, refreshing when stale."""
        now = time.time()
        if self._token and now < self._token_expires_at - _TOKEN_REFRESH_BUFFER_S:
            return self._token

        log.info("requesting fresh IGDB token from Twitch OAuth")
        resp = await self._client.post(
            _TWITCH_OAUTH_URL,
            params={
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "client_credentials",
            },
        )
        resp.raise_for_status()
        body = resp.json()
        token = body.get("access_token") if isinstance(body, dict) else None
        expires_in = body.get("expires_in") if isinstance(body, dict) else None
        if not isinstance(token, str) or not isinstance(expires_in, (int, float)):
            raise RuntimeError("unexpected Twitch OAuth response shape")
        self._token = token
        self._token_expires_at = now + float(expires_in)
        return self._token

    def _build_external_games_query(self, category: int, uids: list[str], *, limit: int) -> str:
        """Construct an APICalypse query body for /external_games."""
        uid_list = ",".join(f'"{u}"' for u in uids)
        return (
            "fields id,game,uid,category;"
            f" where category = {category} & uid = ({uid_list});"
            f" limit {limit};"
        )

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        reraise=True,
    )
    async def _post(self, endpoint: str, body: str) -> list[dict[str, object]]:
        token = await self._ensure_token()
        resp = await self._post_with_token(endpoint, body, token)

        # Reactive refresh on 401 (Twitch revoked our token between calls).
        if resp.status_code == 401:
            log.warning("IGDB returned 401 — forcing token refresh and retrying once")
            self._token = None
            self._token_expires_at = 0.0
            token = await self._ensure_token()
            resp = await self._post_with_token(endpoint, body, token)

        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            return []
        return [row for row in data if isinstance(row, dict)]

    async def _post_with_token(self, endpoint: str, body: str, token: str) -> httpx.Response:
        return await self._client.post(
            f"{_IGDB_BASE}/{endpoint}",
            headers={
                "Client-ID": self._client_id,
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            content=body,
        )

    async def lookup_external_games(
        self, category: int, uids: list[str]
    ) -> dict[str, IGDBExternalMatch]:
        """Map a list of platform UIDs to their IGDB canonical entries.

        Returns a dict of uid -> match for every UID IGDB has a record for.
        Missing keys mean IGDB has no entry for that store ID.

        When a UID maps to multiple `external_games` rows (regional
        re-releases, duplicate IGDB entries), the lowest `game` ID wins —
        that's IGDB's oldest canonical record, which is almost always the
        "main" entry.
        """
        result: dict[str, IGDBExternalMatch] = {}
        if not uids:
            return result

        unique = sorted({str(u) for u in uids if u})
        for i in range(0, len(unique), _MAX_BATCH):
            chunk = unique[i : i + _MAX_BATCH]
            body = self._build_external_games_query(category, chunk, limit=_QUERY_LIMIT)
            rows = await self._post("external_games", body)

            for row in rows:
                uid = row.get("uid")
                game = row.get("game")
                ext_id = row.get("id")
                if not isinstance(uid, str):
                    continue
                if not isinstance(game, int) or not isinstance(ext_id, int):
                    continue

                existing = result.get(uid)
                if existing is None or game < existing.igdb_game_id:
                    result[uid] = IGDBExternalMatch(
                        igdb_game_id=game,
                        igdb_external_game_id=ext_id,
                    )

            log.info(
                "IGDB batch: %d/%d uids processed, %d matches so far",
                min(i + _MAX_BATCH, len(unique)),
                len(unique),
                len(result),
            )
            await asyncio.sleep(self._delay)

        return result

    async def lookup_steam_app_ids(self, app_ids: list[int]) -> dict[int, IGDBExternalMatch]:
        """Convenience wrapper: Steam app_id (int) -> IGDB match."""
        if any(app <= 0 for app in app_ids):
            raise ValueError("Steam app ID must be positive")
        str_matches = await self.lookup_external_games(CATEGORY_STEAM, [str(a) for a in app_ids])
        out: dict[int, IGDBExternalMatch] = {}
        for uid, match in str_matches.items():
            try:
                out[int(uid)] = match
            except ValueError:
                continue
        return out

    async def search_games(
        self, name: str, *, platform_ids: Sequence[int], limit: int = 50
    ) -> list[IGDBGameRecord]:
        """Name-search /games on the given platforms. IGDB ranks by name similarity; the
        result is a candidate list only, never a decision. The default page is 50 (IGDB
        allows 500): a short name with many derivatives (Destiny, Halo, Tekken) must not
        push the exact title off the page and record a false no_match."""
        rows = await self._post("games", build_game_search_query(name, platform_ids, limit=limit))
        await asyncio.sleep(self._delay)
        return [record for row in rows if (record := _record(row)) is not None]
