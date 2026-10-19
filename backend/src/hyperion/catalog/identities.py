"""Assign and resolve Hyperion-owned permanent game and release identities.

Every catalog row (the numeric app_id compatibility key) maps to one opaque
game. Releases are per catalog row and platform: the Steam PC release of a
positive app_id, and each reviewed PlayStation platform the row publishes.
Assignment shares the caller's transaction, is serialized by one advisory lock
and is idempotent. It never deletes, moves or re-keys an identity: names update
in place and a conflicting provider fact is refused before any write. Identities
are live metadata, not ranking input, so assignment never bumps the catalog
version. No network I/O happens here.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.identity_contracts import (
    UUID_PATTERN,
    CatalogIdentityOut,
    ProviderReferenceOut,
    ReleaseIdentityOut,
)
from hyperion.catalog.playstation_registry import PLAYSTATION_CATALOG, PlaystationCatalogEntry
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_identity import (
    CatalogGameIdentity,
    HyperionGame,
    HyperionProviderRef,
    HyperionRelease,
)

GAME_PREFIX = "hyp_g_"
RELEASE_PREFIX = "hyp_r_"
SOURCE_PREFIX = "hyp_s_"
ALIAS = "hyperion_catalog_alias"
IDENTITY_LOCK = 7311920467
PLATFORM_ORDER = {"PC": 0, "PS4": 1, "PS5": 2}
CHUNK = 5000
# Reviewed public registry, keyed by the internal catalog alias. Tests may patch it.
REGISTRY: dict[str, PlaystationCatalogEntry] = {e.catalog_id: e for e in PLAYSTATION_CATALOG}
_PRODUCT = re.compile(
    r"https://store\.playstation\.com/[A-Za-z]{2}-[A-Za-z]{2}/product/"
    r"([A-Z]{2}[0-9]{4}-(CUSA|PPSA)[0-9]{5}_[0-9]{2}-[A-Z0-9]{16})/?"
)
_TITLE_PLATFORM = {"CUSA": "PS4", "PPSA": "PS5"}

Reference = tuple[str, str, str]


class IdentityConflict(ValueError):
    """Assignment would move, duplicate or reinterpret a permanent identity."""


def _format(prefix: str, value: UUID) -> str:
    return prefix + str(value)


def _parse(prefix: str, value: object) -> UUID:
    if not isinstance(value, str) or not re.fullmatch(re.escape(prefix) + UUID_PATTERN, value):
        raise ValueError("invalid Hyperion identifier")
    return UUID(value[len(prefix) :])


def format_game_id(value: UUID) -> str:
    return _format(GAME_PREFIX, value)


def format_release_id(value: UUID) -> str:
    return _format(RELEASE_PREFIX, value)


def format_source_id(value: UUID) -> str:
    return _format(SOURCE_PREFIX, value)


def parse_game_id(value: object) -> UUID:
    return _parse(GAME_PREFIX, value)


def parse_release_id(value: object) -> UUID:
    return _parse(RELEASE_PREFIX, value)


@dataclass(frozen=True)
class PlannedRelease:
    platform: str
    name: str
    references: tuple[Reference, ...]


@dataclass(frozen=True)
class AssignmentResult:
    catalog_rows: int = 0
    games_created: int = 0
    releases_created: int = 0
    releases_renamed: int = 0
    references_created: int = 0


def reviewed_products(entry: PlaystationCatalogEntry) -> dict[str, tuple[str, ...]]:
    """Sony product IDs named by reviewed store URLs, keyed by their title platform."""
    products: dict[str, list[str]] = defaultdict(list)
    for url in entry.source_urls:
        match = _PRODUCT.fullmatch(url)
        if match and match.group(1) not in products[_TITLE_PLATFORM[match.group(2)]]:
            products[_TITLE_PLATFORM[match.group(2)]].append(match.group(1))
    return {platform: tuple(ids) for platform, ids in products.items()}


def planned_releases(
    app_id: int, name: str, playstation_catalog_id: str | None, platforms: Sequence[str]
) -> tuple[PlannedRelease, ...]:
    """Releases one catalog row publishes. Same names never establish sameness."""
    releases = []
    if app_id > 0:
        label = name.strip() or f"Steam app {app_id}"
        releases.append(PlannedRelease("PC", label, (("steam", "app_id", str(app_id)),)))
    if playstation_catalog_id:
        entry = REGISTRY.get(playstation_catalog_id)
        # The reviewed PlayStation edition keeps its own name (base vs GOTY/Complete).
        edition = (entry.name if entry is not None else name).strip() or playstation_catalog_id
        products = reviewed_products(entry) if entry is not None else {}
        for platform in ("PS4", "PS5"):
            if platform in platforms:
                references: tuple[Reference, ...] = (
                    ("playstation", ALIAS, playstation_catalog_id),
                    *(("playstation", "product_id", p) for p in products.get(platform, ())),
                )
                releases.append(PlannedRelease(platform, edition, references))
    return tuple(releases)


def _chunks(values: Sequence[int]) -> Iterator[Sequence[int]]:
    for start in range(0, len(values), CHUNK):
        yield values[start : start + CHUNK]


async def assign_catalog_identities(
    session: AsyncSession, app_ids: Iterable[int] | None = None
) -> AssignmentResult:
    """Give the selected (default: every) catalog row its game and releases.

    The caller owns the transaction. Conflicts raise before anything is written.
    """
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": IDENTITY_LOCK})
    columns = (
        CatalogGame.app_id,
        CatalogGame.name,
        CatalogGame.playstation_catalog_id,
        CatalogGame.platforms,
    )
    if app_ids is None:
        rows = (await session.execute(select(*columns).order_by(CatalogGame.app_id))).all()
    else:
        wanted = sorted(set(app_ids))
        rows = []
        for chunk in _chunks(wanted):
            rows += (
                await session.execute(select(*columns).where(CatalogGame.app_id.in_(chunk)))
            ).all()
    if not rows:
        return AssignmentResult()
    plans = {
        row.app_id: planned_releases(
            row.app_id, row.name, row.playstation_catalog_id, row.platforms or ()
        )
        for row in rows
    }
    targets = sorted(plans)

    mapping: dict[int, UUID] = {}
    releases: dict[tuple[int, str], tuple[UUID, str]] = {}
    # A full backfill reads every identity once; a targeted call reads its rows only.
    selections: list[Sequence[int] | None] = [None] if app_ids is None else list(_chunks(targets))
    for selection in selections:
        query = select(CatalogGameIdentity.app_id, CatalogGameIdentity.game_id)
        release_query = select(
            HyperionRelease.catalog_app_id,
            HyperionRelease.platform,
            HyperionRelease.id,
            HyperionRelease.name,
        )
        if selection is not None:
            query = query.where(CatalogGameIdentity.app_id.in_(selection))
            release_query = release_query.where(HyperionRelease.catalog_app_id.in_(selection))
        mapping.update((await session.execute(query)).tuples().all())
        for app, platform, release, release_name in (await session.execute(release_query)).all():
            releases[(app, platform)] = (release, release_name)

    planned_refs = {
        ref for plan in plans.values() for release in plan for ref in release.references
    }
    holders: dict[Reference, set[tuple[UUID, int]]] = defaultdict(set)
    external_ids = sorted({value for _, _, value in planned_refs})
    for start in range(0, len(external_ids), CHUNK):
        held = await session.execute(
            select(
                HyperionProviderRef.provider,
                HyperionProviderRef.namespace,
                HyperionProviderRef.external_id,
                HyperionProviderRef.release_id,
                HyperionRelease.catalog_app_id,
            )
            .join(HyperionRelease, HyperionRelease.id == HyperionProviderRef.release_id)
            .where(HyperionProviderRef.external_id.in_(external_ids[start : start + CHUNK]))
        )
        for provider, namespace, value, release, app in held.all():
            holders[(provider, namespace, value)].add((release, app))

    # Validate the complete plan before writing: a provider fact never moves.
    claimed: dict[Reference, tuple[int, str]] = {}
    for app in targets:
        for release in plans[app]:
            existing = releases.get((app, release.platform))
            for ref in release.references:
                for holder, holder_app in holders.get(ref, ()):
                    if ref[1] == ALIAS:
                        if holder_app != app:
                            raise IdentityConflict("provider reference belongs to another entry")
                    elif existing is None or holder != existing[0]:
                        raise IdentityConflict("provider reference belongs to another release")
                if ref[1] != ALIAS:
                    owner = claimed.setdefault(ref, (app, release.platform))
                    if owner != (app, release.platform):
                        raise IdentityConflict("provider reference planned for two releases")

    now = datetime.now(UTC)
    new_games = [app for app in targets if app not in mapping]
    for app in new_games:
        mapping[app] = uuid4()
    if new_games:
        await session.execute(insert(HyperionGame), [{"id": mapping[a]} for a in new_games])
        await session.execute(
            insert(CatalogGameIdentity),
            [{"app_id": app, "game_id": mapping[app]} for app in new_games],
        )
    created_releases: list[dict[str, object]] = []
    renamed: list[dict[str, object]] = []
    new_refs: list[dict[str, object]] = []
    for app in targets:
        for release in plans[app]:
            existing = releases.get((app, release.platform))
            if existing is None:
                release_id = uuid4()
                created_releases.append(
                    {
                        "id": release_id,
                        "game_id": mapping[app],
                        "catalog_app_id": app,
                        "platform": release.platform,
                        "name": release.name,
                    }
                )
            else:
                release_id = existing[0]
                if existing[1] != release.name:
                    renamed.append({"id": release_id, "name": release.name, "updated_at": now})
            for provider, namespace, value in release.references:
                if (release_id, app) not in holders.get((provider, namespace, value), ()):
                    new_refs.append(
                        {
                            "release_id": release_id,
                            "provider": provider,
                            "namespace": namespace,
                            "external_id": value,
                        }
                    )
    if created_releases:
        await session.execute(insert(HyperionRelease), created_releases)
    if renamed:
        await session.execute(update(HyperionRelease), renamed)
    if new_refs:
        await session.execute(insert(HyperionProviderRef), new_refs)
    return AssignmentResult(
        catalog_rows=len(rows),
        games_created=len(new_games),
        releases_created=len(created_releases),
        releases_renamed=len(renamed),
        references_created=len(new_refs),
    )


async def _identities_for_games(
    session: AsyncSession, game_ids: Iterable[UUID]
) -> dict[UUID, CatalogIdentityOut]:
    wanted = sorted(set(game_ids))
    if not wanted:
        return {}
    legacy: dict[UUID, list[int]] = defaultdict(list)
    for game, app in (
        await session.execute(
            select(CatalogGameIdentity.game_id, CatalogGameIdentity.app_id).where(
                CatalogGameIdentity.game_id.in_(wanted)
            )
        )
    ).all():
        legacy[game].append(app)
    rows = (
        await session.scalars(select(HyperionRelease).where(HyperionRelease.game_id.in_(wanted)))
    ).all()
    references: dict[UUID, list[ProviderReferenceOut]] = defaultdict(list)
    if rows:
        for ref in await session.scalars(
            select(HyperionProviderRef).where(
                HyperionProviderRef.release_id.in_([row.id for row in rows])
            )
        ):
            # Validated on the way out: a stored value that no longer fits is an error.
            references[ref.release_id].append(
                ProviderReferenceOut.model_validate(
                    {
                        "provider": ref.provider,
                        "namespace": ref.namespace,
                        "external_id": ref.external_id,
                    }
                )
            )
    by_game: dict[UUID, list[HyperionRelease]] = defaultdict(list)
    for row in rows:
        by_game[row.game_id].append(row)
    result = {}
    for game, apps in legacy.items():
        result[game] = CatalogIdentityOut(
            hyperion_game_id=format_game_id(game),
            releases=[
                ReleaseIdentityOut.model_validate(
                    {
                        "hyperion_release_id": format_release_id(release.id),
                        "name": release.name,
                        "platforms": [release.platform],
                        "provider_references": sorted(
                            references[release.id],
                            key=lambda r: (r.provider, r.namespace, r.external_id),
                        ),
                    }
                )
                for release in sorted(
                    by_game[game],
                    key=lambda r: (PLATFORM_ORDER[r.platform], r.catalog_app_id, str(r.id)),
                )
            ],
            legacy_app_ids=sorted(apps),
        )
    return result


async def identities_for_app_ids(
    session: AsyncSession, app_ids: Iterable[int]
) -> dict[int, CatalogIdentityOut]:
    """Bounded read-only lookup by legacy key. Unassigned keys are simply absent."""
    wanted = sorted({app for app in app_ids if type(app) is int and app != 0})
    if not wanted:
        return {}
    mapping: dict[int, UUID] = {}
    for chunk in _chunks(wanted):
        mapping.update(
            (
                await session.execute(
                    select(CatalogGameIdentity.app_id, CatalogGameIdentity.game_id).where(
                        CatalogGameIdentity.app_id.in_(chunk)
                    )
                )
            )
            .tuples()
            .all()
        )
    games = await _identities_for_games(session, mapping.values())
    return {app: games[game] for app, game in mapping.items() if game in games}


async def resolve_catalog_identity(session: AsyncSession, game: UUID) -> CatalogIdentityOut | None:
    return (await _identities_for_games(session, (game,))).get(game)
