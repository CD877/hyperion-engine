"""Xbox title history as connected play evidence.

Joins are conservative: a title joins a catalog game only when its name, with
Xbox/Windows store suffixes removed, matches exactly one Steam catalog entry, or when a
cited IGDB record (``console_title_metadata``) names exactly one Steam release that the
catalog holds. Anything else stays a native Xbox source (tagged from the cited record when
there is one), and an ambiguous exact match marks the candidates as uncertain membership so
discovery never claims they are unplayed. A PlayStation-native row (negative id) is never
Xbox play: when a cited record's IGDB game is published as one and no Steam row joins, that
row is only marked uncertain, so discovery does not offer a game played on Xbox. It is not
library and carries no minutes or completions.
Minutes come from the MinutesPlayed stat (absent means unknown, never zero).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.decision.facets import extract_facets
from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.profile.connected import ConnectedGame, ConnectedHistory, title_key
from hyperion.profile.console_metadata import ConsoleMetadataMap, identified_record, steam_join
from hyperion.profile.external import ExternalGameSource

XBOX_KEY_PREFIX = "xbox:"
JOIN_BASIS_IGDB = "igdb_steam_release"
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
    matched_records: int = 0  # joined by exact name only
    matched_by_igdb: int = 0  # joined through a cited IGDB record's Steam release
    tagged_native: int = 0  # natives carrying cited IGDB tags


def _time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.utcoffset() is not None else None


def _minutes(value: object) -> float:
    # Absent stays 0.0 here: taste weights floor at one minute and reported-hours
    # readers skip zero, so neither reads it as a claim of no play.
    return float(value) if type(value) is int and value >= 0 else 0.0


Key = tuple[UUID | None, str]  # (identity, title id): the same title may exist per identity.


def _latest_unlocks(unlocks: Sequence[XboxEvidence]) -> dict[Key, datetime]:
    """Per identity and title, the latest unlocked achievement time (Xbox 360 history has
    no other date)."""
    latest: dict[Key, datetime] = {}
    for row in unlocks:
        if row.data.get("unlocked") is not True:
            continue
        when = _time(row.data.get("time_unlocked"))
        title_id = row.data.get("title_id") or row.source_key.partition(":")[0]
        if when is None or not isinstance(title_id, str):
            continue
        key = (row.connection_id, title_id)
        if key not in latest or when > latest[key]:
            latest[key] = when
    return latest


def project_xbox(
    titles: Sequence[XboxEvidence],
    stats: Sequence[XboxEvidence],
    catalog: Sequence[tuple[int, str]],
    *,
    unlocks: Sequence[XboxEvidence] = (),
    console_metadata: ConsoleMetadataMap | None = None,
    native_igdb: Mapping[int, tuple[int, ...]] | None = None,
) -> XboxProjection:
    """``native_igdb`` maps an IGDB game id to the non-withdrawn PlayStation-native catalog
    rows carrying it (see ``connected.load_connected_projection``)."""
    index: dict[str, set[int]] = defaultdict(set)
    for app, catalog_name in catalog:
        key = title_key(catalog_name)
        # PlayStation-native rows (negative IDs) are other releases, never Xbox play.
        if key and app > 0:
            index[key].add(app)
    catalog_app_ids = {app for app, _ in catalog if app > 0}
    minutes: dict[Key, float] = {
        (row.connection_id, row.source_key): _minutes(row.data.get("minutes_played"))
        for row in stats
    }
    latest = _latest_unlocks(unlocks)
    # One person's several Xbox identities may hold the same title: one history entry,
    # every play summed, the latest unlock kept.
    by_title: dict[str, list[XboxEvidence]] = defaultdict(list)
    for row in titles:
        by_title[row.source_key].append(row)
    games: list[ConnectedGame] = []
    native: list[ExternalGameSource] = []
    uncertain: set[int] = set()
    considered = matched = matched_igdb = tagged = 0
    for source_key in sorted(by_title):
        rows = sorted(by_title[source_key], key=lambda r: r.observed_at, reverse=True)
        head = rows[0]  # The most recently observed record names the title.
        kind = str(head.data.get("title_type") or "").casefold()
        name = head.data.get("name")
        if kind not in GAME_TITLE_TYPES or not isinstance(name, str) or not title_key(name):
            continue
        considered += 1
        played = sum(minutes.get((row.connection_id, source_key), 0.0) for row in rows)
        observations: list[tuple[datetime, datetime]] = []
        for row in rows:
            # A title's own last unlock wins; only a title without one (Xbox 360 history)
            # takes the latest time among its unlocked achievements.
            last = _time(row.data.get("last_unlock")) or latest.get((row.connection_id, source_key))
            # Xbox 360 history also reports when the title was last played.
            played_at = _time(row.data.get("last_played"))
            if played_at is not None and (last is None or played_at > last):
                last = played_at
            if last is not None:
                observations.append((row.observed_at, last))
        last = max((when for _, when in observations), default=None)
        keys = (XBOX_KEY_PREFIX + source_key,)
        key = xbox_title_key(name)
        hits = index.get(key, set())
        record = identified_record(console_metadata, "xbox", key)
        joined = next(iter(hits)) if len(hits) == 1 else None
        by_igdb = False
        if joined is None and record is not None:
            # The record's own Steam release, when the catalog holds exactly one, is a
            # stronger identity claim than a name hit; it also settles several name hits.
            joined = steam_join(record, catalog_app_ids)
            by_igdb = joined is not None
        if joined is not None:
            if by_igdb:
                matched_igdb += 1
                if joined not in hits:
                    # The record names a row that is not one of the same-named rows, so
                    # nothing says which of those was played: they keep the uncertain mark
                    # they had without the record. (When the record names one of them it
                    # settles the choice and the others lose it.)
                    uncertain.update(hits)
            else:
                matched += 1
            games.append(
                ConnectedGame(
                    joined,
                    played,
                    last,
                    head.observed_at,
                    keys,
                    tuple(observations),
                    played,
                )
            )
            continue
        if len(hits) > 1:
            uncertain.update(hits)
        if record is not None and record.igdb_game_id is not None and native_igdb:
            # Never a join: negative rows are other releases. Only kept out of discovery.
            uncertain.update(native_igdb.get(record.igdb_game_id, ()))
        cited_tags = record.tags if record is not None else ()
        if cited_tags:
            tagged += 1
        native.append(
            ExternalGameSource(
                source_id=f"xbox:{key}",
                platform="xbox",
                name=record.name if record is not None else name,
                tags=cited_tags,
                facets=tuple(extract_facets(dict.fromkeys(cited_tags, 1), record.name))
                if record is not None
                else (),
                playtime_minutes=played,
                source_keys=keys,
                observed_at=head.observed_at,
                last_played_at=last,
                metadata_source_urls=record.source_urls if record is not None else (),
                play_observations=tuple(observations),
            )
        )
    return XboxProjection(
        tuple(games),
        tuple(native),
        frozenset(uncertain),
        considered,
        matched,
        matched_igdb,
        tagged,
    )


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
            xbox_minutes=existing.xbox_minutes + game.xbox_minutes,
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
        xbox_matched_by_name=history.xbox_matched_by_name + xbox.matched_records,
        xbox_matched_by_igdb=history.xbox_matched_by_igdb + xbox.matched_by_igdb,
        xbox_tagged_native=history.xbox_tagged_native + xbox.tagged_native,
        xbox_untagged_native=history.xbox_untagged_native
        + len(xbox.native_games)
        - xbox.tagged_native,
    )


async def load_xbox_rows(
    session: AsyncSession, steam_id: int, generation: UUID
) -> tuple[tuple[XboxEvidence, ...], tuple[XboxEvidence, ...], tuple[XboxEvidence, ...]]:
    """(title rows, MinutesPlayed rows, timed unlocked achievements) for the account's
    current incarnation only. Locked achievements and quarantined times are never loaded."""
    rows = (
        await session.scalars(
            select(XboxEvidence)
            .join(XboxConnection, XboxConnection.id == XboxEvidence.connection_id)
            .where(
                XboxEvidence.steam_id == steam_id,
                XboxEvidence.auth_generation == generation,
                XboxConnection.steam_id == steam_id,
                XboxConnection.auth_generation == generation,
                or_(
                    XboxEvidence.kind.in_(("title", "stat")),
                    and_(
                        XboxEvidence.kind == "achievement",
                        XboxEvidence.data["unlocked"].astext == "true",
                        XboxEvidence.data["time_unlocked"].astext.is_not(None),
                    ),
                ),
            )
        )
    ).all()
    return (
        tuple(r for r in rows if r.kind == "title"),
        tuple(r for r in rows if r.kind == "stat"),
        tuple(r for r in rows if r.kind == "achievement"),
    )


def is_xbox_key(source_key: str) -> bool:
    return source_key.startswith(XBOX_KEY_PREFIX)
