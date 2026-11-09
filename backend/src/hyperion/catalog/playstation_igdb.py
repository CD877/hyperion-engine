"""PlayStation catalog expansion from IGDB (operator command, no request or worker path).

Part A labels Steam catalog rows that IGDB records as released on PS4 or PS5, so the
PlayStation scope sees them. Every label is backed by a provenance row in
``catalog_igdb_platforms`` citing the IGDB record; nothing is guessed and no tie is broken:
two games claiming one Steam app, two Steam rows sharing one IGDB game, or an existing
canonical id that disagrees all leave the row unlabelled.

Rules: docs/superpowers/specs/2026-11-09-playstation-catalog-expansion-design.md (5.3).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.console_titles import ACCEPTED_GAME_TYPES
from hyperion.catalog.igdb import PLAYSTATION_WALK_FIELDS, IGDBGameRecord
from hyperion.catalog.playstation_registry import registry_title_keys
from hyperion.catalog.store import publish_catalog_changes
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from hyperion.profile.connected import title_key

PS_LABELS: Mapping[int, str] = {48: "PS4", 167: "PS5"}
REASK_AFTER = timedelta(days=30)
MIN_NATIVE_TAGS = 3
DEFAULT_MIN_RATINGS = 10
# Steam app ids asked of IGDB per call (the client batches by 250 as well; the pass chunks
# so a failure part-way is a failure of the run, never a half-applied result).
FLAG_BATCH = 250
_EXAMPLES = 25
# Resolutions whose provenance names the IGDB game the Steam row resolved to.
_GROUPED = frozenset({"flagged", "not_on_playstation", "shared_release", "native_owned"})


class PlaystationIGDB(Protocol):
    async def lookup_steam_games(
        self, app_ids: Sequence[int]
    ) -> dict[int, tuple[IGDBGameRecord, ...]]: ...

    async def games_by_ids(
        self, ids: Sequence[int], *, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> dict[int, IGDBGameRecord]: ...

    def walk_playstation_games(
        self, *, min_ratings: int | None, fields: str = PLAYSTATION_WALK_FIELDS
    ) -> AsyncIterator[IGDBGameRecord]: ...


@dataclass(frozen=True)
class PartResult:
    counts: dict[str, int]
    examples: dict[str, list[str]]  # at most 25 names per resolution
    changed: int  # catalog rows whose content changed (provenance-only writes do not count)


class _Tally:
    def __init__(self) -> None:
        self.counts: dict[str, int] = defaultdict(int)
        self.examples: dict[str, list[str]] = defaultdict(list)
        self.changed = 0

    def record(self, resolution: str, name: str) -> None:
        self.counts[resolution] += 1
        if len(self.examples[resolution]) < _EXAMPLES:
            self.examples[resolution].append(name)

    def result(self) -> PartResult:
        return PartResult(
            dict(self.counts), {k: list(v) for k, v in self.examples.items()}, self.changed
        )


# ---------------------------------------------------------------------------
# Part A: Steam rows
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SteamFlagDecision:
    app_id: int
    resolution: str
    record: IGDBGameRecord | None = None
    parent: IGDBGameRecord | None = None
    labels: tuple[str, ...] = ()


def _group_key(record: IGDBGameRecord) -> int:
    """An edition and the game it is an edition of are one release: the parent's id."""
    return record.version_parent or record.game_id


def _labels(record: IGDBGameRecord, parent: IGDBGameRecord | None) -> tuple[str, ...]:
    platforms = set(record.platforms) | set(parent.platforms if parent else ())
    return tuple(PS_LABELS[p] for p in sorted(platforms & PS_LABELS.keys()))


def decide_steam_flags(
    app_ids: Sequence[int],
    claims: Mapping[int, tuple[IGDBGameRecord, ...]],
    parents: Mapping[int, IGDBGameRecord],
    *,
    native_igdb_ids: frozenset[int],
    existing_igdb: Mapping[int, int | None],
    known_groups: Mapping[int, int] | None = None,
) -> list[SteamFlagDecision]:
    """Pure decision per Steam app id, spec 5.3 steps 3 to 6.

    ``claims`` holds every game claiming each app id; ``parents`` the ``version_parent``
    records fetched by id; ``native_igdb_ids`` the IGDB ids native catalog rows carry;
    ``existing_igdb`` each row's own ``igdb_game_id``. ``known_groups`` maps Steam rows
    outside this batch, already checked, to the IGDB game they resolved to: a game is
    shared when two Steam catalog rows resolve to it, whenever each was checked."""
    batch = set(app_ids)
    resolved: dict[int, tuple[IGDBGameRecord, IGDBGameRecord | None, int]] = {}
    out: dict[int, SteamFlagDecision] = {}
    for app in app_ids:
        accepted = {r.game_id: r for r in claims.get(app, ()) if r.game_type in ACCEPTED_GAME_TYPES}
        if not accepted:
            out[app] = SteamFlagDecision(app, "no_match")
        elif len(accepted) > 1:
            out[app] = SteamFlagDecision(app, "ambiguous")
        else:
            record = next(iter(accepted.values()))
            parent = parents.get(record.version_parent) if record.version_parent else None
            resolved[app] = (record, parent, _group_key(record))
    members: dict[int, set[int]] = defaultdict(set)
    for app, (_, _, group) in resolved.items():
        members[group].add(app)
    for app, group in (known_groups or {}).items():
        if app not in batch:
            members[group].add(app)
    for app, (record, parent, group) in resolved.items():
        labels = _labels(record, parent)
        existing = existing_igdb.get(app)
        if len(members[group]) > 1:
            out[app] = SteamFlagDecision(app, "shared_release", record, parent)
        elif {record.game_id, group} & native_igdb_ids:
            out[app] = SteamFlagDecision(app, "native_owned", record, parent)
        elif existing is not None and existing not in (record.game_id, group):
            # canonical-ids broke a tie by lowest id; a different game than IGDB's Steam
            # claim is not something this command settles.
            out[app] = SteamFlagDecision(app, "ambiguous", record, parent)
        elif not labels:
            out[app] = SteamFlagDecision(app, "not_on_playstation", record, parent)
        else:
            out[app] = SteamFlagDecision(app, "flagged", record, parent, labels)
    return [out[app] for app in app_ids]


def _platforms_after(
    current: Sequence[str], previous_added: Sequence[str], labels: Sequence[str]
) -> tuple[list[str], list[str]]:
    """(row platforms, labels this command added). Only labels the command added earlier may
    be removed; a label the row already carried on its own is never claimed or removed."""
    stale = set(previous_added) - set(labels)
    kept = [p for p in current if p not in stale]
    added = sorted((set(previous_added) & set(labels)) | (set(labels) - set(current)))
    if not labels:
        return kept, []
    return ["PC", *sorted((set(kept) | set(labels)) - {"PC"})], added


def _is_due(prov: CatalogIgdbPlatform | None, now: datetime, refresh: bool) -> bool:
    if prov is None or refresh or prov.resolution == "native_owned":
        return True
    return now - prov.checked_at > REASK_AFTER


async def _write_platforms(
    session: AsyncSession,
    app_id: int,
    current: Sequence[str],
    platforms: list[str],
    extra: dict[str, object] | None = None,
) -> bool:
    changes: dict[str, object] = dict(extra or {})
    if platforms != list(current):
        changes["platforms"] = platforms
    if not changes:
        return False
    return await publish_catalog_changes(session, app_id, changes, bump=False)


async def run_flag_pass(
    session: AsyncSession,
    client: PlaystationIGDB,
    *,
    now: datetime,
    refresh: bool,
    limit: int | None,
) -> PartResult:
    """Check every due Steam catalog row against IGDB and label or unlabel it.

    The caller owns the transaction and the catalog-version bump."""
    rows = (
        await session.execute(
            select(
                CatalogGame.app_id,
                CatalogGame.name,
                CatalogGame.igdb_game_id,
                CatalogGame.platforms,
            )
            .where(CatalogGame.app_id > 0, CatalogGame.playstation_catalog_id.is_(None))
            .order_by(CatalogGame.app_id)
        )
    ).all()
    by_app = {row.app_id: row for row in rows}
    provenance = {p.app_id: p for p in (await session.scalars(select(CatalogIgdbPlatform))).all()}
    native_ids = frozenset(
        game_id
        for game_id in (
            await session.scalars(
                select(CatalogGame.igdb_game_id).where(
                    CatalogGame.app_id < 0,
                    CatalogGame.metadata_status != "withdrawn",
                    CatalogGame.igdb_game_id.is_not(None),
                )
            )
        ).all()
        if game_id is not None
    )
    reserved = registry_title_keys()
    tally = _Tally()

    due: list[int] = []
    owned: list[int] = []
    for row in rows:
        if not _is_due(provenance.get(row.app_id), now, refresh):
            continue
        (owned if title_key(row.name) in reserved else due).append(row.app_id)
    if limit is not None:
        due = due[:limit]

    claims: dict[int, tuple[IGDBGameRecord, ...]] = {}
    for i in range(0, len(due), FLAG_BATCH):
        claims.update(await client.lookup_steam_games(due[i : i + FLAG_BATCH]))
    parent_ids = sorted(
        {
            r.version_parent
            for found in claims.values()
            for r in found
            if r.version_parent is not None and r.game_type in ACCEPTED_GAME_TYPES
        }
    )
    parents: dict[int, IGDBGameRecord] = {}
    for i in range(0, len(parent_ids), FLAG_BATCH):
        parents.update(await client.games_by_ids(parent_ids[i : i + FLAG_BATCH]))

    batch = set(due) | set(owned)
    known_groups = {
        app: prov.igdb_parent_game_id or prov.igdb_game_id
        for app, prov in provenance.items()
        if prov.origin == "steam_flag"
        and app not in batch
        and prov.igdb_game_id is not None
        and prov.resolution in _GROUPED
    }
    decisions = [SteamFlagDecision(app, "registry_owned") for app in owned]
    decisions += decide_steam_flags(
        due,
        claims,
        parents,
        native_igdb_ids=native_ids,
        existing_igdb={app: by_app[app].igdb_game_id for app in due},
        known_groups=known_groups,
    )
    for decision in sorted(decisions, key=lambda d: d.app_id):
        row = by_app[decision.app_id]
        prov = provenance.get(decision.app_id)
        platforms, added = _platforms_after(
            row.platforms, prov.added_platforms if prov else (), decision.labels
        )
        extra: dict[str, object] = {}
        if decision.resolution == "flagged" and row.igdb_game_id is None and decision.record:
            extra["igdb_game_id"] = decision.record.game_id
        if await _write_platforms(session, decision.app_id, row.platforms, platforms, extra):
            tally.changed += 1
        record, parent = decision.record, decision.parent
        union = set(record.platforms if record else ()) | set(parent.platforms if parent else ())
        values: dict[str, object] = {
            "origin": "steam_flag",
            "resolution": decision.resolution,
            "igdb_game_id": record.game_id if record else None,
            "igdb_parent_game_id": record.version_parent if record else None,
            "igdb_url": (record.url or None) if record else None,
            "igdb_game_type": record.game_type if record else None,
            "igdb_platforms": sorted(union),
            "added_platforms": added,
            "playstation_store_url": None,
            "tag_map_version": None,
            "withdrawn_reason": None,
            "checked_at": now,
        }
        if prov is None:
            session.add(CatalogIgdbPlatform(app_id=decision.app_id, **values))
        else:
            for name, value in values.items():
                setattr(prov, name, value)
        tally.record(decision.resolution, row.name)

    # A game two rows share is flagged on neither: a row checked in an earlier run that is
    # now one of two takes its label back, without being asked again.
    shared = {
        _group_key(d.record) for d in decisions if d.resolution == "shared_release" and d.record
    }
    for app, group in sorted(known_groups.items()):
        prov = provenance[app]
        if group not in shared or prov.resolution != "flagged":
            continue
        row = by_app[app]
        platforms, _ = _platforms_after(row.platforms, prov.added_platforms, ())
        if await _write_platforms(session, app, row.platforms, platforms):
            tally.changed += 1
        prov.resolution = "shared_release"
        prov.added_platforms = []
        tally.record("shared_release", row.name)
    await session.flush()
    return tally.result()
