"""Account-scoped Hyperion identity annotations for imported PlayStation records.

Annotations are computed live from the same projection that builds the profile,
so identity can never claim more than the taste evidence does. A record binds to
a release only with reviewed positive platform evidence; edition aliases and
trophy sets spanning releases keep only the parent game; conflicting evidence
stays explicitly uncertain. Only the stable source identities are stored, as
account-owned rows removed with their evidence. Raw provider data is untouched.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.identities import format_game_id, format_release_id, format_source_id
from hyperion.models.game_identity import CatalogGameIdentity, HyperionRelease
from hyperion.models.psn import PsnEvidence, PsnSourceIdentity
from hyperion.profile.connected import ConnectedProjection, RowDecision, load_connected_projection

IdentityStatus = Literal["release", "game", "title_match", "uncertain", "unmatched", "excluded"]
SourceKey = tuple[str, str]
_JOINED: Mapping[str, IdentityStatus] = {
    "reviewed_release": "release",
    "reviewed_game": "game",
    "edition_alias": "game",
    "exact_title": "title_match",
    # IGDB-driven joins: a cited game's native catalog row (with or without one positive
    # platform) and the Steam release a record cites.
    "igdb_release": "release",
    "igdb_game": "game",
    "igdb_steam_release": "game",
}


@dataclass(frozen=True)
class SourceBinding:
    status: IdentityStatus
    basis: str
    app_id: int | None = None
    platform: str | None = None
    candidates: tuple[int, ...] = ()


def _game_binding(decision: RowDecision | None) -> SourceBinding:
    if decision is None or decision.outcome == "excluded":
        return SourceBinding("excluded", decision.basis if decision else "not_game")
    if decision.candidates:
        # A contradicted reviewed release or same-named catalog rows: never forced.
        return SourceBinding("uncertain", decision.basis, candidates=decision.candidates)
    if decision.outcome == "joined":
        status = _JOINED[decision.basis]
        platform = decision.platform if status == "release" else None
        return SourceBinding(status, decision.basis, decision.app_id, platform)
    return SourceBinding("unmatched", decision.basis)


def _trophy_platforms(row: PsnEvidence) -> set[str]:
    platform = row.data.get("trophyTitlePlatform")
    return {p.strip() for p in platform.upper().split(",")} if isinstance(platform, str) else set()


def _represented_binding(
    row: PsnEvidence, standing: Iterable[tuple[str, bool]], games: Mapping[SourceKey, SourceBinding]
) -> SourceBinding:
    """A trophy set inherits at most what its representative game records prove."""
    members = [(games[("game", key)], exact) for key, exact in standing]
    apps = {binding.app_id for binding, _ in members}
    platforms = _trophy_platforms(row)
    if members and None not in apps and len(apps) == 1:
        app = next(iter(apps))
        if (
            len(platforms) == 1
            and all(exact and b.status == "release" for b, exact in members)
            and {b.platform for b, _ in members} == platforms
        ):
            return SourceBinding("release", "trophy_set_release", app, next(iter(platforms)))
        status: IdentityStatus = (
            "title_match" if any(b.status == "title_match" for b, _ in members) else "game"
        )
        basis = "trophy_set_spans_releases" if len(platforms) > 1 else "trophy_set_game"
        return SourceBinding(status, basis, app)
    candidates = sorted(
        {c for b, _ in members for c in b.candidates}
        | {b.app_id for b, _ in members if b.app_id is not None}
    )
    if candidates:
        return SourceBinding("uncertain", "trophy_set_ambiguous", candidates=tuple(candidates))
    return SourceBinding("unmatched", "trophy_set_unmatched")


def classify_sources(projection: ConnectedProjection) -> dict[SourceKey, SourceBinding]:
    """Bind every game record and trophy set exactly as far as evidence supports."""
    bindings = {
        ("game", row.source_key): _game_binding(projection.decisions.get(row.source_key))
        for row in projection.game_rows
    }
    supplemental = {
        row.source_key.removeprefix("trophy-title:") for row in projection.trophies.supplemental
    }
    for row in projection.title_rows:
        key = ("title", row.source_key)
        if row.source_key in supplemental:
            bindings[key] = _game_binding(
                projection.decisions.get("trophy-title:" + row.source_key)
            )
        elif row.source_key in projection.trophies.represented:
            bindings[key] = _represented_binding(
                row, projection.trophies.represented[row.source_key], bindings
            )
        else:
            bindings[key] = SourceBinding("excluded", "unnamed_trophy_set")
    return bindings


def eligible_sources(bindings: Mapping[SourceKey, SourceBinding]) -> list[SourceKey]:
    """Media and unnamed/unrecognized records receive no identity."""
    return sorted(key for key, binding in bindings.items() if binding.status != "excluded")


async def mint_source_identities(
    session: AsyncSession, owner: int, generation: UUID, connection_id: UUID
) -> int:
    """Create missing stable source identities. Caller holds the account lock."""
    projection = await load_connected_projection(session, owner, generation)
    rows = [
        {
            "id": uuid4(),
            "steam_id": owner,
            "auth_generation": generation,
            "connection_id": connection_id,
            "source_kind": kind,
            "source_key": key,
        }
        for kind, key in eligible_sources(classify_sources(projection))
    ]
    created = 0
    for start in range(0, len(rows), 500):
        result = await session.execute(
            insert(PsnSourceIdentity)
            .values(rows[start : start + 500])
            .on_conflict_do_nothing(constraint="uq_psn_source_identity")
            .returning(PsnSourceIdentity.id)
        )
        created += len(result.all())
    return created


@dataclass(frozen=True)
class IdentityAnnotations:
    projection: ConnectedProjection
    values: Mapping[SourceKey, dict[str, object]]

    def get(self, kind: str, key: str) -> dict[str, object]:
        return dict(self.values.get((kind, key), UNANNOTATED))


UNANNOTATED: Mapping[str, object] = {
    "identity_status": "excluded",
    "hyperion_game_id": None,
    "hyperion_release_id": None,
    "hyperion_source_id": None,
    "uncertain_hyperion_game_ids": [],
}


async def load_identity_annotations(
    session: AsyncSession, owner: int, generation: UUID, connection_id: UUID
) -> IdentityAnnotations:
    """Bounded read-only annotations for one account's PSN records."""
    projection = await load_connected_projection(session, owner, generation)
    bindings = classify_sources(projection)
    apps = {b.app_id for b in bindings.values() if b.app_id is not None} | {
        c for b in bindings.values() for c in b.candidates
    }
    games: dict[int, UUID] = {}
    releases: dict[tuple[int, str], UUID] = {}
    if apps:
        games = dict(
            (
                await session.execute(
                    select(CatalogGameIdentity.app_id, CatalogGameIdentity.game_id).where(
                        CatalogGameIdentity.app_id.in_(sorted(apps))
                    )
                )
            )
            .tuples()
            .all()
        )
        for app, platform, release in (
            await session.execute(
                select(
                    HyperionRelease.catalog_app_id, HyperionRelease.platform, HyperionRelease.id
                ).where(HyperionRelease.catalog_app_id.in_(sorted(apps)))
            )
        ).all():
            releases[(app, platform)] = release
    sources = {
        (kind, key): identity
        for identity, kind, key in (
            await session.execute(
                select(
                    PsnSourceIdentity.id,
                    PsnSourceIdentity.source_kind,
                    PsnSourceIdentity.source_key,
                ).where(
                    PsnSourceIdentity.connection_id == connection_id,
                    PsnSourceIdentity.steam_id == owner,
                    PsnSourceIdentity.auth_generation == generation,
                )
            )
        ).all()
    }
    values: dict[SourceKey, dict[str, object]] = {}
    for key, binding in bindings.items():
        game = games.get(binding.app_id) if binding.app_id is not None else None
        release = (
            releases.get((binding.app_id, binding.platform))
            if binding.status == "release" and binding.app_id is not None and binding.platform
            else None
        )
        source = sources.get(key) if binding.status != "excluded" else None
        values[key] = {
            "identity_status": binding.status,
            "hyperion_game_id": format_game_id(game) if game else None,
            "hyperion_release_id": format_release_id(release) if release else None,
            "hyperion_source_id": format_source_id(source) if source else None,
            "uncertain_hyperion_game_ids": [
                format_game_id(games[c]) for c in binding.candidates if c in games
            ],
        }
    return IdentityAnnotations(projection, values)
