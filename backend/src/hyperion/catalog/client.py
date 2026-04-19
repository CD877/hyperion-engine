"""SteamSpy HTTP client.

Fetches paginated catalog data from SteamSpy (no API key required).
Rate-limits requests to respect SteamSpy's recommended ~1 req/s cadence.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from hyperion.catalog.schemas import SteamSpyApp, parse_steamspy_page

log = logging.getLogger(__name__)

_STEAMSPY_BASE = "https://steamspy.com/api.php"
_EMPTY_PAGE_THRESHOLD = 5  # stop after N consecutive empty pages


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429,) or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


class SteamSpyClient:
    def __init__(
        self,
        request_delay_s: float = 1.1,
        timeout_s: float = 30.0,
    ) -> None:
        self._delay = request_delay_s
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_s),
            headers={"Accept": "application/json"},
        )

    async def __aenter__(self) -> SteamSpyClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._client.aclose()

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        reraise=True,
    )
    async def _get_page_raw(self, page: int) -> dict[str, object]:
        resp = await self._client.get(
            _STEAMSPY_BASE, params={"request": "all", "page": page}
        )
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            return {}
        return dict(data)

    async def stream_pages(
        self, max_pages: int = 100
    ) -> AsyncIterator[tuple[int, list[SteamSpyApp]]]:
        """Yield (page_num, apps) for each non-empty SteamSpy page."""
        empty_streak = 0
        for page in range(max_pages):
            try:
                raw = await self._get_page_raw(page)
            except Exception as exc:
                log.warning("steamspy page %d failed: %s", page, exc)
                empty_streak += 1
                if empty_streak >= _EMPTY_PAGE_THRESHOLD:
                    log.info(
                        "stopping after %d consecutive failures at page %d", empty_streak, page
                    )
                    return
                continue

            apps = parse_steamspy_page(raw)
            if not apps:
                empty_streak += 1
                log.debug("page %d returned 0 apps (streak=%d)", page, empty_streak)
                if empty_streak >= _EMPTY_PAGE_THRESHOLD:
                    log.info("catalog complete at page %d", page)
                    return
            else:
                empty_streak = 0
                yield page, apps

            await asyncio.sleep(self._delay)
