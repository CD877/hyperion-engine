"""Frozen storage adapter for the existing canonical retrieval and real R1 builder."""

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from math import sqrt
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import DateTime

from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.catalog.store import catalog_feature_from_game
from hyperion.evaluation.dataset import canonical
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.builder import BUILDER_VERSION, build_profile_from_data
from hyperion.profile.contracts import ProfileSnapshot
from hyperion.recommender.channels import RetrievalQuery, excluded_app_ids, is_eligible
from hyperion.recommender.contracts import RankingInputs, RunRequest


def transient[Model](model: type[Model], row: Mapping[str, Any], *, subject: int = 101) -> Model:
    """Fixed ORM columns only; legacy aliases never enter integer owner columns."""
    columns = model.__table__.columns  # type: ignore[attr-defined]
    values = {}
    for column in columns:
        if column.name in {"steam_id", "user_steam_id"}:
            values[column.name] = subject
        elif column.name in row:
            value = row[column.name]
            if value is not None and isinstance(column.type, DateTime) and isinstance(value, str):
                value = datetime.fromisoformat(value)
            values[column.name] = value
    return model(**values)


@dataclass(frozen=True)
class Comparator:
    policy: str
    mode: str
    scope: str
    app_ids: tuple[int, ...]
    artifact: str


@dataclass(frozen=True)
class FrozenInputs:
    ranking: RankingInputs
    features: tuple[CatalogFeatureData, ...]
    playtime: tuple[tuple[int, int], ...]
    comparators: tuple[Comparator, ...]
    as_of: datetime
    coverage: ImmutableMapping[str, object]
    source_manifest_sha256: str
    title_groups: tuple[tuple[int, str], ...] = ()
    # The captured catalog's IDF: frozen generation selects its fingerprint with it,
    # exactly as SQL generation selects with the live catalog's.
    tag_idf: ImmutableMapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "coverage", freeze_mapping(self.coverage))
        object.__setattr__(self, "tag_idf", freeze_mapping(self.tag_idf))


def build_frozen_inputs(capture: Mapping[str, Any]) -> FrozenInputs:
    manifest, data = capture["manifest"], capture["artifacts"]
    as_of = datetime.fromisoformat(manifest["as_of"])
    catalog = tuple(transient(CatalogGame, row) for row in data["catalog.jsonl"])
    games = tuple(transient(OwnedGame, row) for row in data["owned_games.json"])
    if any(row.get("subject") not in {None, "subject-1"} for row in data["owned_games.json"]):
        raise ValueError("unsupported captured subject")
    preferences = PreferencesOut(
        revision=1, facet_weights=data["preferences.json"]["preferences"]["facet_weights"]
    )
    membership = frozenset(g.app_id for g in games)
    result = build_profile_from_data(
        101,
        games,
        tuple(transient(PlayerUnlock, r) for r in data["player_unlocks.json"]),
        catalog,
        tuple(transient(GameAchievementPct, r) for r in data["game_achievement_pcts.json"]),
        as_of=as_of,
        declared_inputs=preferences,
        expected_encoder_version=None,
        current_owned_app_ids=membership,
        tag_idf=data["tag_idf.json"],
    )
    version = hashlib.sha256(
        canonical(
            {
                "capture": capture["manifest_sha256"],
                "builder": BUILDER_VERSION,
                "as_of": as_of.isoformat(),
                "membership": "legacy_owned_projection",
                "encoder": None,
            }
        )
    ).hexdigest()
    snapshot = ProfileSnapshot(
        uuid5(NAMESPACE_URL, version),
        version,
        result.profile,
        BUILDER_VERSION,
        1,
        manifest["catalog_version"],
        result.source_contributions,
    )
    states = {
        r["app_id"]: UserGameState(r["app_id"], excluded=True) for r in data["excluded_games.json"]
    }
    ranking = RankingInputs(
        UUID(int=1),
        snapshot,
        preferences,
        states,
        manifest["catalog_version"],
        preferences.revision,
        0,
        0,
        frozenset(),
        hashlib.sha256(b"[]").hexdigest(),
        None,
        None,
        membership,
    )
    features = tuple(catalog_feature_from_game(game) for game in catalog)
    supported = {f.app_id for f in features}
    minutes = sum(g.playtime_forever or 0 for g in games)
    coverage = {
        "owned_titles": len(games),
        "catalog_owned_titles": len(membership & supported),
        "missing_owned_catalog": len(membership - supported),
        "catalog_title_fraction": len(membership & supported) / len(games) if games else None,
        "catalog_playtime_fraction": sum(
            g.playtime_forever or 0 for g in games if g.app_id in supported
        )
        / minutes
        if minutes
        else None,
        "verified_embedding_titles": 0,
        "membership_basis": "legacy_owned_projection",
        "source_freshness": "unknown",
        "relevance_labels": 0,
    }
    comparators = [
        Comparator(
            "familiar-only",
            mode,
            "discovery",
            tuple(r["app_id"] for r in data["familiar_only.json"]["all_candidates"]),
            "familiar_only.json",
        )
        for mode in ("similar", "playstyle", "mood")
    ]
    for mode in ("similar", "playstyle", "mood"):
        comparators.append(
            Comparator(
                "legacy",
                mode,
                "discovery",
                tuple(r["app_id"] for r in data[f"legacy_{mode}_top20.json"]),
                f"legacy_{mode}_top20.json",
            )
        )
        # Scope-project recorded items using the same frozen ownership universe.
        items = data[f"legacy_{mode}_decision_report.json"]["items"]
        for scope, owned in (("library", True), ("discovery", False)):
            selected = tuple(r["app_id"] for r in items if (r["app_id"] in membership) is owned)
            comparators.append(
                Comparator(
                    "legacy-decision", mode, scope, selected, f"legacy_{mode}_decision_report.json"
                )
            )
    groups: dict[int, str] = {}
    group_ids: set[str] = set()
    for group in manifest["title_groups"]:
        key = group.get("group_id")
        members = group.get("app_ids")
        if (
            not isinstance(key, str)
            or not key
            or key in group_ids
            or not isinstance(members, list)
            or not members
        ):
            raise ValueError("invalid title group")
        group_ids.add(key)
        for app in members:
            if type(app) is not int or app <= 0 or app in groups:
                raise ValueError("ambiguous title group member")
            groups[app] = key
    return FrozenInputs(
        ranking,
        features,
        tuple((g.app_id, g.playtime_forever or 0) for g in games),
        tuple(comparators),
        as_of,
        coverage,
        capture["manifest_sha256"],
        tuple(sorted(groups.items())),
        tag_idf={str(tag): float(idf) for tag, idf in data["tag_idf.json"].items()},
    )


class FrozenRepository:
    """Only storage predicates/order/page behavior; canonical channels own policy."""

    def __init__(
        self,
        features: tuple[CatalogFeatureData, ...],
        inputs: RankingInputs,
        request: RunRequest,
        playtime: tuple[tuple[int, int], ...],
        *,
        expected_encoder_version: str | None,
        feature_index: Mapping[str, CatalogFeatureData] | None = None,
    ) -> None:
        self.rows = features
        self.by_hash = (
            feature_index if feature_index is not None else {f.feature_hash: f for f in features}
        )
        self.inputs, self.request = inputs, request
        self.playtime = dict(playtime)
        self.encoder = expected_encoder_version
        self.blocked = excluded_app_ids(inputs)

    async def load_sources(self, hashes: Iterable[str]) -> dict[str, CatalogFeatureData]:
        return {h: self.by_hash[h] for h in hashes if h in self.by_hash}

    async def load_apps(self, app_ids: Iterable[int]) -> dict[int, CatalogFeatureData]:
        wanted = set(app_ids)
        return {f.app_id: f for f in self.rows if f.app_id in wanted}

    async def ensure(self, features: Iterable[CatalogFeatureData]) -> None:
        if any(self.by_hash.get(f.feature_hash) != f for f in features):
            raise ValueError("frozen feature integrity failure")

    async def fetch(self, query: RetrievalQuery) -> tuple[CatalogFeatureData, ...]:
        if not 1 <= query.limit <= 300 or not 0 <= query.offset <= 1200:
            raise ValueError("bounded catalog query required")
        from hyperion.catalog.feature_contracts import platform_matches

        rows = [
            f
            for f in self.rows
            if is_eligible(f.app_id, self.inputs, self.request)
            and platform_matches(f.app_id, f.platforms, self.request.context.platform)
            and f.app_id not in query.omit_app_ids
        ]

        def attributes(f: CatalogFeatureData) -> bool:
            return bool(
                {t.casefold() for t, _ in f.tags} & {t.casefold() for t in query.tags}
                or set(f.facets) & set(query.facets)
            )

        if query.kind == "vector":
            if len(query.vector) != 384:
                raise ValueError("vector retrieval requires 384 dimensions")
            # Mirror SQL predicates; the canonical orchestration separately rejects
            # stale actual name/tag input after conversion, consuming the same page.
            rows = [
                f
                for f in rows
                if f.embedding is not None
                and f.canonical_input_hash is not None
                and f.embedding_input_hash == f.canonical_input_hash
                and self.encoder
                and f.embedding_encoder_version == self.encoder
            ]

            def distance(f: CatalogFeatureData) -> float:
                vector = f.embedding or ()
                denominator = sqrt(sum(v * v for v in vector) * sum(v * v for v in query.vector))
                return (
                    1 - sum(a * b for a, b in zip(vector, query.vector, strict=True)) / denominator
                    if denominator
                    else float("inf")
                )

            rows.sort(key=lambda f: (distance(f), f.app_id))
        elif query.kind == "attributes":
            rows = [f for f in rows if attributes(f)]
            rows.sort(key=lambda f: (-f.reviews, f.app_id))
        elif query.kind == "backlog":
            rows = [f for f in rows if f.app_id in self.inputs.library_app_ids]
            rows.sort(key=lambda f: (not attributes(f), self.playtime.get(f.app_id, 0), f.app_id))
        else:
            rows = [f for f in rows if f.app_id not in self.inputs.library_app_ids]
            rows.sort(
                key=lambda f: (
                    hashlib.md5(f"{query.sampling_seed}:{f.app_id}".encode()).hexdigest(),
                    -f.reviews,
                    f.app_id,
                )
            )
        if self.request.context.platform == "all":
            native = [f for f in rows if f.app_id < 0]
            steam = [f for f in rows if f.app_id > 0]
            rows = [
                group[index]
                for index in range(max(len(native), len(steam)))
                for group in (native, steam)
                if index < len(group)
            ]
        return tuple(rows[query.offset : query.offset + query.limit])
