"""Operator command: resolve native console titles through IGDB into ``console_title_metadata``.

``python -m hyperion.catalog console-metadata`` is the only caller of IGDB for console
titles; no profile, request or worker path reaches a provider. For every Xbox or PlayStation
title in a connected history that would stay a native source (no exact catalog join, no
reviewed PlayStation entry) it asks IGDB for candidates on the title's platforms, accepts a
record only under the exact-key rule in ``console_titles.choose_record``, and stores the
record's catalog-vocabulary tags and Steam uids with the IGDB URL as the citation. A reviewed
alias (``profile/console_aliases.py``) is a hypothesis IGDB must confirm under the same rule.

The command reads provider title names and platform strings only, never minutes, dates or
unlocks, and writes only public game metadata. A run that wrote or changed at least one row
ends with one ``bump_catalog_version`` in the same transaction, so profile snapshots and saved
runs rebuild; ``--dry-run`` writes and bumps nothing.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.catalog.console_titles import (
    Resolution,
    choose_record,
    key_for,
    platform_ids_for,
)
from hyperion.catalog.igdb import IGDBGameRecord
from hyperion.catalog.igdb_vocabulary import (
    IGDB_TAG_MAP_VERSION,
    keyword_vocabulary,
    map_attributes,
    missing_targets,
)
from hyperion.catalog.playstation_registry import lookup_playstation_catalog
from hyperion.data_versions import bump_catalog_version
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.models.psn import PsnEvidence
from hyperion.models.xbox import XboxEvidence
from hyperion.profile.connected import GAME_CATEGORIES, edition_alias_keys, title_key
from hyperion.profile.console_aliases import CONSOLE_ALIASES_VERSION, alias_for
from hyperion.profile.playstation_metadata import lookup_playstation_metadata
from hyperion.profile.xbox_history import GAME_TITLE_TYPES, xbox_title_key

log = logging.getLogger(__name__)

IDENTIFIED = frozenset({"matched", "aliased"})
REASK_AFTER = timedelta(days=30)
MAX_CONSECUTIVE_FAILURES = 20
# Provenance stamps: re-recording them never changes what the profile reads, so they do not
# count as a change (and never bump the catalog version) on their own.
_STAMPS = frozenset({"alias_version", "mapping_version"})


class GameSearcher(Protocol):
    async def search_games(
        self, name: str, *, platform_ids: Sequence[int], limit: int = 50
    ) -> list[IGDBGameRecord]: ...


@dataclass(frozen=True)
class NativeTitle:
    platform_family: str
    title_key: str
    provider_name: str
    # Raw provider platform strings/categories, deduped and sorted. "" stands for a row
    # whose platform is missing, which makes the search use the whole family set.
    platform_values: tuple[str, ...]


@dataclass(frozen=True)
class ConsoleMetadataResult:
    considered: int
    asked: int
    matched: int
    aliased: int
    ambiguous: int
    no_match: int
    changed: int
    version_bumped: bool
    dry_run: bool
    elapsed_s: float
    lines: tuple[str, ...]  # one report line per title asked


async def collect_native_titles(
    session: AsyncSession, *, platform_family: str | None = None
) -> list[NativeTitle]:
    """Distinct console titles across all accounts that would stay native: names and
    platform values only. A title is skipped when the projection would join it anyway
    (exactly one catalog hit by the family's key, or a PlayStation edition alias) or, for
    PlayStation, when the reviewed registry covers it. A trophy-only title is never joined by
    name (``project_history`` clears its hits), so for those rows only the registry and the
    edition aliases take it out, not the catalog hit count."""
    catalog = (await session.execute(select(CatalogGame.app_id, CatalogGame.name))).all()
    # The Xbox projection joins only positive (Steam) ids; the PlayStation projection's
    # index also holds PlayStation-native (negative) rows.
    steam_index: dict[str, set[int]] = defaultdict(set)
    all_index: dict[str, set[int]] = defaultdict(set)
    for app, name in catalog:
        key = title_key(name)
        if key:
            all_index[key].add(app)
            if app > 0:
                steam_index[key].add(app)

    names: dict[tuple[str, str], set[str]] = defaultdict(set)
    platforms: dict[tuple[str, str], set[str]] = defaultdict(set)

    def add(family: str, name: str, values: Sequence[str]) -> None:
        key = key_for(family)(name)
        if key:
            names[(family, key)].add(name)
            platforms[(family, key)].update(values or ("",))

    if platform_family in (None, "xbox"):
        xbox_rows = await session.execute(
            select(
                XboxEvidence.data["name"].astext,
                XboxEvidence.data["title_type"].astext,
                XboxEvidence.data["platform"].astext,
            )
            .where(XboxEvidence.kind == "title")
            .distinct()
        )
        for name, title_type, platform in xbox_rows:
            if not isinstance(name, str) or (title_type or "").casefold() not in GAME_TITLE_TYPES:
                continue
            if len(steam_index.get(xbox_title_key(name), ())) == 1:
                continue  # joins by exact name already
            add("xbox", name, (platform or "",))

    if platform_family in (None, "playstation"):
        psn_rows = await session.execute(
            select(
                PsnEvidence.kind,
                PsnEvidence.data["name"].astext,
                PsnEvidence.data["category"].astext,
                PsnEvidence.data["trophyTitleName"].astext,
                PsnEvidence.data["trophyTitlePlatform"].astext,
            )
            .where(PsnEvidence.kind.in_(("game", "title")))
            .distinct()
        )
        edition_aliases = edition_alias_keys()
        for kind, name, category, trophy_name, trophy_platform in psn_rows:
            if kind == "game":
                if category not in GAME_CATEGORIES:
                    continue
                values: Sequence[str] = (category,)
            else:
                name = trophy_name
                values = tuple(p.strip() for p in (trophy_platform or "").split(",") if p.strip())
            if not isinstance(name, str):
                continue
            key = title_key(name)
            if (
                (kind == "game" and len(all_index.get(key, ())) == 1)
                or key in edition_aliases
                or lookup_playstation_metadata(name) is not None
                or lookup_playstation_catalog(name) is not None
            ):
                continue
            add("playstation", name, values)

    return [
        NativeTitle(
            family,
            key,
            sorted(names[(family, key)])[0],
            tuple(sorted(platforms[(family, key)])),
        )
        for family, key in sorted(names)
    ]


def is_due(
    row: ConsoleTitleMetadata | None, *, now: datetime, alias_version: str, refresh: bool
) -> bool:
    """No row, or ``--refresh``: ask. An identified row is stable otherwise. An ambiguous or
    no_match row is re-asked after 30 days or when the reviewed alias file changed."""
    if row is None or refresh:
        return True
    if row.resolution in IDENTIFIED:
        return False
    return now - row.checked_at > REASK_AFTER or row.alias_version != alias_version


async def load_tag_vocabulary(session: AsyncSession) -> frozenset[str]:
    """The live catalog tag vocabulary: every distinct tag key on a catalog row."""
    keys = await session.scalars(
        text(
            "SELECT DISTINCT k FROM catalog_games, LATERAL jsonb_object_keys("
            "CASE WHEN jsonb_typeof(tags) = 'object' THEN tags ELSE '{}'::jsonb END) AS k"
        )
    )
    return frozenset(keys.all())


def _steam_ids(uids: Sequence[str]) -> list[int]:
    ids: list[int] = []
    for uid in uids:
        if uid.isascii() and uid.isdecimal() and int(uid) > 0 and int(uid) not in ids:
            ids.append(int(uid))
    return ids


def _values(
    title: NativeTitle,
    decision: Resolution,
    platform_ids: Sequence[int],
    vocabulary: frozenset[str],
    keyword_vocab: dict[str, str],
) -> dict[str, Any]:
    record = decision.record
    tags = (
        list(
            map_attributes(
                genres=record.genres,
                themes=record.themes,
                player_perspectives=record.player_perspectives,
                game_modes=record.game_modes,
                keywords=record.keywords,
                vocabulary=vocabulary,
                keyword_vocab=keyword_vocab,
            )
        )
        if record
        else []
    )
    return {
        "provider_name": title.provider_name,
        "resolution": decision.resolution,
        "match_basis": decision.match_basis,
        "igdb_game_id": record.game_id if record else None,
        "igdb_name": record.name if record else None,
        "igdb_url": (record.url or None) if record else None,
        "igdb_game_type": record.game_type if record else None,
        "igdb_platforms": list(record.platforms) if record else [],
        "first_release_year": record.first_release_year if record else None,
        "steam_app_ids": _steam_ids(record.steam_uids) if record else [],
        "provider_platform_ids": list(platform_ids),
        "tags": tags,
        "raw_attributes": {
            "genres": list(record.genres) if record else [],
            "themes": list(record.themes) if record else [],
            "player_perspectives": list(record.player_perspectives) if record else [],
            "game_modes": list(record.game_modes) if record else [],
            "keywords": list(record.keywords) if record else [],
            "candidate_ids": list(decision.candidate_ids),
        },
        "mapping_version": IGDB_TAG_MAP_VERSION,
        "alias_version": CONSOLE_ALIASES_VERSION,
    }


def _line(title: NativeTitle, values: dict[str, Any]) -> str:
    return "\t".join(
        (
            title.platform_family,
            title.provider_name,
            values["resolution"],
            values["match_basis"] or "-",
            values["igdb_name"] or "-",
            values["igdb_url"] or "-",
            ", ".join(values["tags"]),
        )
    )


async def _resolve(
    searcher: GameSearcher, title: NativeTitle, platform_ids: Sequence[int]
) -> Resolution:
    """Ask IGDB for the provider's spelling; when that finds no game and the reviewed alias
    file names a full title, ask for that and apply the same exact-key rule to it."""
    key_fn = key_for(title.platform_family)
    candidates = await searcher.search_games(title.provider_name, platform_ids=platform_ids)
    found = choose_record(title.title_key, candidates, key_fn)
    alias_title = alias_for(title.platform_family, title.provider_name)
    if found.resolution != "no_match" or alias_title is None:
        return found
    alias_candidates = (
        candidates
        if alias_title == title.provider_name
        else await searcher.search_games(alias_title, platform_ids=platform_ids)
    )
    hit = choose_record(key_fn(alias_title), alias_candidates, key_fn)
    if hit.resolution == "matched":
        return Resolution("aliased", "reviewed_alias", hit.record, hit.candidate_ids)
    return hit  # an ambiguous full title stays ambiguous; a miss stays no_match


async def refresh_console_metadata(
    sessionmaker: async_sessionmaker[AsyncSession],
    searcher: GameSearcher,
    *,
    dry_run: bool,
    refresh: bool,
    platform_family: str | None,
    limit: int | None,
    now: datetime | None = None,
) -> ConsoleMetadataResult:
    started = time.monotonic()
    now = now or datetime.now(UTC)
    lines: list[str] = []
    counts = {"matched": 0, "aliased": 0, "ambiguous": 0, "no_match": 0}
    asked = changed = failures = attempts = 0
    bumped = False
    async with sessionmaker() as session:
        titles = await collect_native_titles(session, platform_family=platform_family)
        vocabulary = await load_tag_vocabulary(session)
        keyword_vocab = keyword_vocabulary(vocabulary)  # once per run, not per title
        dropped = missing_targets(vocabulary)
        if dropped:
            log.warning(
                "IGDB tag map targets absent from the live catalog vocabulary are dropped: %s",
                ", ".join(sorted(dropped)),
            )
        existing = {
            (row.platform_family, row.title_key): row
            for row in (await session.scalars(select(ConsoleTitleMetadata))).all()
        }
        for title in titles:
            row = existing.get((title.platform_family, title.title_key))
            if not is_due(row, now=now, alias_version=CONSOLE_ALIASES_VERSION, refresh=refresh):
                continue
            if limit is not None and attempts >= limit:
                break  # the budget counts searches attempted, failed ones included
            attempts += 1
            platform_ids = platform_ids_for(title.platform_family, title.platform_values)
            try:
                decision = await _resolve(searcher, title, platform_ids)
            except Exception as error:
                failures += 1
                log.warning(
                    "IGDB search failed (%d consecutive): %s", failures, type(error).__name__
                )
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    lines.append(f"ABORTED\t{failures} consecutive IGDB search failures")
                    break
                continue
            failures = 0
            asked += 1
            counts[decision.resolution] += 1
            values = _values(title, decision, platform_ids, vocabulary, keyword_vocab)
            lines.append(_line(title, values))
            if row is None:
                session.add(
                    ConsoleTitleMetadata(
                        platform_family=title.platform_family,
                        title_key=title.title_key,
                        resolved_at=now,
                        checked_at=now,
                        **values,
                    )
                )
                changed += 1
                continue
            if any(
                getattr(row, name) != value for name, value in values.items() if name not in _STAMPS
            ):
                changed += 1
            if (row.resolution, row.igdb_game_id) != (values["resolution"], values["igdb_game_id"]):
                row.resolved_at = now
            for name, value in values.items():
                setattr(row, name, value)
            row.checked_at = now
        if dry_run:
            await session.rollback()
        else:
            if changed:
                await bump_catalog_version(session)
                bumped = True
            await session.commit()
    return ConsoleMetadataResult(
        considered=len(titles),
        asked=asked,
        matched=counts["matched"],
        aliased=counts["aliased"],
        ambiguous=counts["ambiguous"],
        no_match=counts["no_match"],
        changed=changed,
        version_bumped=bumped,
        dry_run=dry_run,
        elapsed_s=round(time.monotonic() - started, 2),
        lines=tuple(lines),
    )
