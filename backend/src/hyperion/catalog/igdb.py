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
from collections.abc import AsyncIterator, Sequence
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
_EXTERNAL_SOURCE_PLAYSTATION = 36  # PlayStation Store US

# The PlayStation catalog command's reads. PS4 = 48, PS5 = 167. The accepted game types are
# the console-title set (console_titles.ACCEPTED_GAME_TYPES, pinned equal by a test; that
# module imports this one, so the set is spelled out here). New queries filter
# external_game_source, never the deprecated category.
PLAYSTATION_PLATFORM_IDS = (48, 167)
PLAYSTATION_GAME_TYPES = (0, 4, 8, 9, 10, 11)
PLAYSTATION_WALK_FIELDS = (
    GAME_SEARCH_FIELDS
    + ",version_parent,parent_game,total_rating_count,cover.image_id,"
    + "external_games.url,external_games.platform"
)
# The unfloored name pass also reads each game's Steam externals: an edition that never
# clears the rating floor can still be the game's Steam release. It reads game_type because
# an expanded game (type 10) is an edition only together with its parent_game.
PLAYSTATION_NAME_FIELDS = (
    "name,alternative_names.name,game_type,category,version_parent,parent_game,"
    "external_games.external_game_source,external_games.category,external_games.uid"
)
STEAM_CLAIM_FIELDS = (
    "uid,game.id,game.name,game.url,game.game_type,game.category,game.platforms,"
    "game.version_parent,game.parent_game"
)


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
    # The PlayStation catalog command's fields; defaults keep every older constructor valid.
    version_parent: int | None = None
    total_rating_count: int | None = None
    cover_image_id: str | None = None
    # The record's own PlayStation Store (source 36) entries as (platform id or None, url).
    playstation_store_urls: tuple[tuple[int | None, str], ...] = ()
    # IGDB models an expanded game (game_type 10: a Director's Cut) with parent_game rather
    # than version_parent; the catalog command reads both through one rule.
    parent_game: int | None = None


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


def _external_source(item: dict[str, object]) -> int | None:
    source = _int(item.get("external_game_source"))
    return source if source is not None else _int(item.get("category"))


def _steam_uids(external_games: object) -> tuple[str, ...]:
    if not isinstance(external_games, list):
        return ()
    uids: list[str] = []
    for item in external_games:
        if not isinstance(item, dict) or not isinstance(item.get("uid"), str):
            continue
        if _external_source(item) == _EXTERNAL_SOURCE_STEAM:
            uids.append(item["uid"])
    return tuple(uids)


def _playstation_store_urls(external_games: object) -> tuple[tuple[int | None, str], ...]:
    if not isinstance(external_games, list):
        return ()
    urls: list[tuple[int | None, str]] = []
    for item in external_games:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str):
            continue
        if _external_source(item) == _EXTERNAL_SOURCE_PLAYSTATION:
            urls.append((_int(item.get("platform")), item["url"]))
    return tuple(urls)


def _cover_image_id(cover: object) -> str | None:
    image_id = cover.get("image_id") if isinstance(cover, dict) else None
    return image_id if isinstance(image_id, str) and image_id else None


def build_playstation_walk_query(
    *, after_id: int, min_ratings: int | None, fields: str, limit: int = _QUERY_LIMIT
) -> str:
    """APICalypse body for one keyset page of the PS4/PS5 walk on /games: accepted game types
    only, ``id > after_id`` ascending, and a rating-count floor when one is given."""
    platforms = ",".join(str(p) for p in PLAYSTATION_PLATFORM_IDS)
    types = ",".join(str(t) for t in PLAYSTATION_GAME_TYPES)
    where = f"platforms = ({platforms}) & game_type = ({types}) & id > {int(after_id)}"
    if min_ratings is not None:
        where += f" & total_rating_count >= {int(min_ratings)}"
    return f"fields {fields}; where {where}; sort id asc; limit {int(limit)};"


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
        version_parent=_int(row.get("version_parent")),
        total_rating_count=_int(row.get("total_rating_count")),
        cover_image_id=_cover_image_id(row.get("cover")),
        playstation_store_urls=_playstation_store_urls(row.get("external_games")),
        parent_game=_int(row.get("parent_game")),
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
        # Form body, as Twitch documents it. Never the query string: a URL is printed by the
        # HTTP library's request log and by every HTTPStatusError, and the secret with it.
        resp = await self._client.post(
            _TWITCH_OAUTH_URL,
            data={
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

    async def lookup_steam_games(
        self, app_ids: Sequence[int]
    ) -> dict[int, tuple[IGDBGameRecord, ...]]:
        """Every IGDB game that claims each Steam app id, sorted by game id.

        ``/external_games`` rows with ``external_game_source = 1`` and the claimed game
        expanded inline. A uid claimed by two games returns both: the caller decides, no
        tie is broken here. App ids IGDB does not know are absent. Batches are 250 uids; a
        batch whose answer fills IGDB's 500-row page is untrusted (rows past the cut are
        missing, and a missing claim would read as no_match), so it is split in half and
        each half asked again, down to one uid. One uid that still fills a page raises."""
        if any(app <= 0 for app in app_ids):
            raise ValueError("Steam app ID must be positive")
        requested = sorted(set(app_ids))
        claims: dict[int, dict[int, IGDBGameRecord]] = {}
        for i in range(0, len(requested), _MAX_BATCH):
            chunk = requested[i : i + _MAX_BATCH]
            wanted = set(chunk)
            for row in await self._steam_claim_rows(chunk):
                uid = row.get("uid")
                game = row.get("game")
                if not isinstance(uid, str) or not uid.isdecimal():
                    continue
                if not isinstance(game, dict) or int(uid) not in wanted:
                    continue
                record = _record(game)
                if record is not None:
                    claims.setdefault(int(uid), {})[record.game_id] = record
        return {
            app: tuple(by_game[game_id] for game_id in sorted(by_game))
            for app, by_game in claims.items()
        }

    async def _steam_claim_rows(self, uids: Sequence[int]) -> list[dict[str, object]]:
        uid_list = ",".join(f'"{app}"' for app in uids)
        body = (
            f"fields {STEAM_CLAIM_FIELDS};"
            f" where external_game_source = {_EXTERNAL_SOURCE_STEAM} & uid = ({uid_list});"
            f" limit {_QUERY_LIMIT};"
        )
        rows = await self._post("external_games", body)
        await asyncio.sleep(self._delay)
        if len(rows) < _QUERY_LIMIT:
            return rows
        if len(uids) == 1:
            raise RuntimeError(
                f"IGDB returned a full {_QUERY_LIMIT}-row page for one Steam uid; "
                "its claims cannot be read completely"
            )
        log.warning("IGDB Steam claim batch of %d filled the page; splitting", len(uids))
        middle = len(uids) // 2
        return await self._steam_claim_rows(uids[:middle]) + await self._steam_claim_rows(
            uids[middle:]
        )

    async def games_by_ids(
        self, ids: Sequence[int], *, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> dict[int, IGDBGameRecord]:
        """``/games`` records by IGDB id, in batches of 250. Unknown ids are absent."""
        requested = sorted(set(ids))
        found: dict[int, IGDBGameRecord] = {}
        for i in range(0, len(requested), _MAX_BATCH):
            chunk = ",".join(str(game_id) for game_id in requested[i : i + _MAX_BATCH])
            rows = await self._post(
                "games", f"fields {fields}; where id = ({chunk}); limit {_QUERY_LIMIT};"
            )
            for row in rows:
                record = _record(row)
                if record is not None:
                    found[record.game_id] = record
            await asyncio.sleep(self._delay)
        return found

    async def walk_playstation_games(
        self, *, min_ratings: int | None, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> AsyncIterator[IGDBGameRecord]:
        """Every accepted PS4/PS5 game, by keyset pages on ``id``, until a short page.
        ``min_ratings=None`` walks without the rating floor."""
        after_id = 0
        while True:
            rows = await self._post(
                "games",
                build_playstation_walk_query(
                    after_id=after_id, min_ratings=min_ratings, fields=fields
                ),
            )
            await asyncio.sleep(self._delay)
            for row in rows:
                record = _record(row)
                if record is not None:
                    yield record
            if len(rows) < _QUERY_LIMIT:
                return
            last = _int(rows[-1].get("id"))
            if last is None or last <= after_id:
                raise RuntimeError("IGDB walk cursor did not advance")
            after_id = last
