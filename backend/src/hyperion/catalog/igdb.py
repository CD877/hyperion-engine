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
from dataclasses import dataclass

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


@dataclass(frozen=True)
class IGDBExternalMatch:
    """A resolved mapping from a store UID to IGDB's canonical game record."""

    igdb_game_id: int
    igdb_external_game_id: int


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
    async def _post_external_games(self, body: str) -> list[dict[str, object]]:
        token = await self._ensure_token()
        resp = await self._post_with_token(body, token)

        # Reactive refresh on 401 (Twitch revoked our token between calls).
        if resp.status_code == 401:
            log.warning("IGDB returned 401 — forcing token refresh and retrying once")
            self._token = None
            self._token_expires_at = 0.0
            token = await self._ensure_token()
            resp = await self._post_with_token(body, token)

        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            return []
        return [row for row in data if isinstance(row, dict)]

    async def _post_with_token(self, body: str, token: str) -> httpx.Response:
        return await self._client.post(
            f"{_IGDB_BASE}/external_games",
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
            rows = await self._post_external_games(body)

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
