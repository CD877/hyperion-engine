"""Domain objects for catalog seeding. No I/O."""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass

_OWNERS_RE = re.compile(r"[\d,]+")


def _parse_owners_min(owners_str: str) -> int:
    """'50,000,000 .. 100,000,000' → 50000000. Returns 0 on parse failure."""
    match = _OWNERS_RE.search(owners_str)
    if not match:
        return 0
    return int(match.group().replace(",", ""))


def steam_cover_url(app_id: int) -> str:
    return f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg"


@dataclass(frozen=True)
class SteamSpyApp:
    app_id: int
    name: str
    positive: int
    negative: int
    owners_min: int
    avg_playtime_forever: int  # minutes
    tags: dict[str, int] | None = None

    def __post_init__(self) -> None:
        if self.app_id <= 0:
            raise ValueError("Steam app ID must be positive")

    @property
    def total_reviews(self) -> int:
        return self.positive + self.negative

    @property
    def cover_url(self) -> str:
        return steam_cover_url(self.app_id)


def parse_steamspy_page(raw: dict[str, object]) -> list[SteamSpyApp]:
    """Parse one SteamSpy ?request=all&page=N response → list[SteamSpyApp].

    Defensively handles missing keys and malformed entries.
    """
    apps: list[SteamSpyApp] = []
    for key, value in raw.items():
        if not isinstance(value, dict):
            continue
        try:
            app_id = int(key)
            name = str(value.get("name") or "")
            positive = int(value.get("positive") or 0)
            negative = int(value.get("negative") or 0)
            owners_raw = value.get("owners") or ""
            owners_min = _parse_owners_min(str(owners_raw))
            avg_playtime = int(value.get("average_forever") or 0)
            raw_tags = value.get("tags")
            tags: dict[str, int] | None = {} if isinstance(raw_tags, dict) else None
            if isinstance(raw_tags, dict) and tags is not None:
                for tag, count in raw_tags.items():
                    with contextlib.suppress(ValueError, TypeError):
                        tags[str(tag)] = int(count)
            apps.append(
                SteamSpyApp(
                    app_id=app_id,
                    name=name,
                    positive=positive,
                    negative=negative,
                    owners_min=owners_min,
                    avg_playtime_forever=avg_playtime,
                    tags=tags,
                )
            )
        except (ValueError, TypeError, KeyError):
            continue
    return apps
