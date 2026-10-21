"""Xbox title history as connected play evidence.

Joins are conservative: a title joins a catalog game only when its name, with
Xbox/Windows store suffixes removed, matches exactly one Steam catalog entry.
Anything else stays a native Xbox source, and an ambiguous exact match marks the
candidates as uncertain membership so discovery never claims they are unplayed.
Minutes come from the MinutesPlayed stat (absent means unknown, never zero).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.profile.connected import ConnectedGame, ConnectedHistory, title_key
from hyperion.profile.external import ExternalGameSource

XBOX_KEY_PREFIX = "xbox:"
GAME_TITLE_TYPES = frozenset({"game", "dgame"})
# Store-surface suffixes that name the storefront, not the game.
_STORE_SUFFIX = re.compile(
    r"\s*[-–:]?\s*(?:for\s+)?(?:windows\s*10|windows|xbox\s+one\s+edition|xbox\s+one|"
    r"xbox\s+series\s+x\s*\|?\s*s|xbox\s+edition|pc\s+edition)\s*$",
    re.IGNORECASE,
)


def xbox_title_key(name: str) -> str:
    stripped = name
    for _ in range(2):  # "Gears of War: Ultimate Edition for Windows 10" style suffixes
        stripped = _STORE_SUFFIX.sub("", stripped).strip()
    return title_key(stripped or name)


@dataclass(frozen=True)
class XboxProjection:
    games: tuple[ConnectedGame, ...] = ()
    native_games: tuple[ExternalGameSource, ...] = ()
    uncertain_app_ids: frozenset[int] = frozenset()
    title_records: int = 0
    matched_records: int = 0


def _time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.utcoffset() is not None else None


def _minutes(value: object) -> float:
    return float(value) if type(value) is int and value >= 0 else 0.0


def project_xbox(
    titles: Sequence[XboxEvidence],
    stats: Sequence[XboxEvidence],
    catalog: Sequence[tuple[int, str]],
) -> XboxProjection:
    index: dict[str, set[int]] = defaultdict(set)
    for app, catalog_name in catalog:
        key = title_key(catalog_name)
        # PlayStation-native rows (negative IDs) are other releases, never Xbox play.
        if key and app > 0:
            index[key].add(app)
    minutes = {row.source_key: _minutes(row.data.get("minutes_played")) for row in stats}
    games: list[ConnectedGame] = []
    native: list[ExternalGameSource] = []
    uncertain: set[int] = set()
    considered = matched = 0
    for row in sorted(titles, key=lambda r: r.source_key):
        kind = str(row.data.get("title_type") or "").casefold()
        name = row.data.get("name")
        if kind not in GAME_TITLE_TYPES or not isinstance(name, str) or not title_key(name):
            continue
        considered += 1
        played = minutes.get(row.source_key, 0.0)
        last = _time(row.data.get("last_unlock"))
        observations = ((row.observed_at, last),) if last is not None else ()
        keys = (XBOX_KEY_PREFIX + row.source_key,)
        hits = index.get(xbox_title_key(name), set())
        if len(hits) == 1:
            matched += 1
            games.append(
                ConnectedGame(next(iter(hits)), played, last, row.observed_at, keys, observations)
            )
            continue
        if len(hits) > 1:
            uncertain.update(hits)
        native.append(
            ExternalGameSource(
                source_id=f"xbox:{xbox_title_key(name)}",
                platform="xbox",
                name=name,
                tags=(),
                facets=(),
                playtime_minutes=played,
                source_keys=keys,
                observed_at=row.observed_at,
                last_played_at=last,
                play_observations=observations,
            )
        )
    return XboxProjection(tuple(games), tuple(native), frozenset(uncertain), considered, matched)


def merge_history(history: ConnectedHistory, xbox: XboxProjection) -> ConnectedHistory:
    """One play history across platforms: the same catalog game sums its minutes."""
    if not xbox.games and not xbox.native_games and not xbox.uncertain_app_ids:
        return history
    by_app = {game.app_id: game for game in history.games}
    for game in xbox.games:
        existing = by_app.get(game.app_id)
        if existing is None:
            by_app[game.app_id] = game
            continue
        dates = [d for d in (existing.last_played_at, game.last_played_at) if d is not None]
        by_app[game.app_id] = replace(
            existing,
            playtime_minutes=existing.playtime_minutes + game.playtime_minutes,
            last_played_at=max(dates) if dates else None,
            observed_at=max(existing.observed_at, game.observed_at),
            source_keys=tuple(sorted({*existing.source_keys, *game.source_keys})),
            play_observations=existing.play_observations + game.play_observations,
        )
    joined = frozenset(by_app)
    return replace(
        history,
        games=tuple(by_app[app] for app in sorted(by_app)),
        native_games=history.native_games + xbox.native_games,
        uncertain_app_ids=(history.uncertain_app_ids | xbox.uncertain_app_ids) - joined,
    )


async def load_xbox_rows(
    session: AsyncSession, steam_id: int, generation: UUID
) -> tuple[tuple[XboxEvidence, ...], tuple[XboxEvidence, ...]]:
    """(title rows, MinutesPlayed rows) for the account's current incarnation only."""
    rows = (
        await session.scalars(
            select(XboxEvidence)
            .join(XboxConnection, XboxConnection.id == XboxEvidence.connection_id)
            .where(
                XboxEvidence.steam_id == steam_id,
                XboxEvidence.auth_generation == generation,
                XboxConnection.steam_id == steam_id,
                XboxConnection.auth_generation == generation,
                XboxEvidence.kind.in_(("title", "stat")),
            )
        )
    ).all()
    return (
        tuple(r for r in rows if r.kind == "title"),
        tuple(r for r in rows if r.kind == "stat"),
    )


def is_xbox_key(source_key: str) -> bool:
    return source_key.startswith(XBOX_KEY_PREFIX)
