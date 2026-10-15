"""Legacy retrieval plus the bounded canonical SQL repository.

fetch_candidates retains its historical policy until R3 activation. The separate
SQLCandidateRepository consumes current explicit scope/states and only performs
bounded SQL reads and caller-transaction-owned immutable public feature writes.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import Text, and_, case, cast, false, func, literal, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.catalog.store import (
    catalog_feature_from_game,
    ensure_public_features,
    load_public_features,
)
from hyperion.decision import facets as facet_rules
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.excluded_game import ExcludedGame
from hyperion.models.owned_game import OwnedGame
from hyperion.recommender.channels import RetrievalQuery, excluded_app_ids
from hyperion.recommender.contracts import RankingInputs, RunRequest

_POOL_SIZE = 200
_MIN_REVIEWS = 50
_ABANDONED_PLAYTIME_MINUTES = 120  # >2hrs
_ABANDONED_INACTIVE_DAYS = 90


async def fetch_candidates(
    session: AsyncSession,
    steam_id: int,
    taste_embedding: list[float],
    pool_size: int = _POOL_SIZE,
) -> list[CatalogGame]:
    """Return up to pool_size catalog games closest to taste_embedding,
    excluding owned, abandoned, and low-review titles.
    """
    # 1. Owned app_ids
    owned_result = await session.execute(
        select(OwnedGame.app_id).where(OwnedGame.steam_id == steam_id)
    )
    owned_app_ids = {row[0] for row in owned_result}

    # 2. Abandoned app_ids: owned with >2hrs playtime AND no playtime in 90 days
    abandoned_cutoff = datetime.now(UTC) - timedelta(days=_ABANDONED_INACTIVE_DAYS)
    abandoned_result = await session.execute(
        select(OwnedGame.app_id).where(
            OwnedGame.steam_id == steam_id,
            OwnedGame.playtime_forever > _ABANDONED_PLAYTIME_MINUTES,
            (OwnedGame.rtime_last_played == None)  # noqa: E711
            | (OwnedGame.rtime_last_played < abandoned_cutoff),
        )
    )
    abandoned_app_ids = {row[0] for row in abandoned_result}

    # 3. User-excluded app_ids: cross-platform "already played" blocklist.
    # Steam API can't see PS5 / Xbox / Switch plays, so we let users mark
    # those games manually. Composite PK on excluded_games means the
    # lookup is a simple steam_id-filtered scan.
    excluded_result = await session.execute(
        select(ExcludedGame.app_id).where(ExcludedGame.steam_id == steam_id)
    )
    user_excluded_app_ids = {row[0] for row in excluded_result}
    excluded_ids = owned_app_ids | abandoned_app_ids | user_excluded_app_ids

    # 4. pgvector kNN — fetch a larger pool to absorb filter losses
    fetch_n = pool_size + len(excluded_ids) + 50
    knn_result = await session.execute(
        select(CatalogGame)
        .where(
            CatalogGame.embedding.isnot(None),
            CatalogGame.app_id.not_in(excluded_ids) if excluded_ids else True,  # type: ignore[arg-type]
            (CatalogGame.positive + CatalogGame.negative) >= _MIN_REVIEWS,
        )
        .order_by(CatalogGame.embedding.cosine_distance(taste_embedding))
        .limit(fetch_n)
    )
    candidates = list(knn_result.scalars())
    return candidates[:pool_size]


def _tag_filter(*names: str) -> ColumnElement[bool]:
    keys = func.jsonb_object_keys(CatalogGame.tags).table_valued("tag").render_derived()
    return (
        select(literal(1))
        .select_from(keys)
        .where(func.lower(keys.c.tag).in_(tuple(n.lower() for n in names)))
        .exists()
    )


def facet_predicate(facet: str) -> ColumnElement[bool]:
    """SQL lookup mirrors the existing finite facet vocabulary, tested for parity.

    No indexed facets exist. PostgreSQL evaluates these bounded-result predicates;
    the canonical extractor is still applied by catalog_feature_from_game/readback.
    Python word boundaries become PostgreSQL ARE word boundaries, not backspaces.
    """
    tag = _tag_filter

    def name(pattern: str) -> ColumnElement[bool]:
        return CatalogGame.name.op("~*")(pattern.replace(r"\b", r"\y"))

    rules = {
        "netherrealm_cinematic_fighter": name(facet_rules._NETHERREALM_NAMES.pattern),
        "traditional_2d_fighter": or_(
            tag("2D Fighter"), and_(tag("Fighting"), tag("Arcade", "Classic", "Retro"))
        ),
        "anime_fighter": and_(tag("Fighting", "2D Fighter"), tag("Anime")),
        "platform_fighter": or_(
            tag("Platform Fighter"),
            name(r"\b(brawlhalla|multiversus|rivals of aether|nickelodeon all\-?star)"),
        ),
        "tag_fighter": or_(
            tag("Tag Fighter"), name(r"\b(marvel\s+vs|capcom\s+vs|skullgirls|king of fighters)")
        ),
        "3d_fighter": or_(
            tag("3D Fighter"), name(r"\b(tekken|soulcalibur|virtua fighter|dead or alive)")
        ),
        "arena_fighter": or_(
            tag("Arena Fighter"),
            name(r"\b(naruto.*ultimate ninja storm|jump force|power rangers.*battle)"),
        ),
        "jrpg": tag("JRPG"),
        "action_rpg": tag("Action RPG", "Action-RPG", "ARPG"),
        "tactical_rpg": or_(tag("Tactical RPG"), and_(tag("Turn-Based Tactics"), tag("RPG"))),
        "crpg": tag("CRPG", "Isometric"),
        "soulslike": or_(
            tag("Souls-like", "Soulslike", "Souls"), name(facet_rules._SOULSLIKE_NAMES)
        ),
        "open_world_rpg": and_(tag("RPG"), tag("Open World")),
        "party_based_rpg": tag("Party-Based RPG"),
        "4x": tag("4X"),
        "grand_strategy": tag("Grand Strategy"),
        "turn_based_tactics": tag("Turn-Based Tactics"),
        "management": and_(tag("Management"), ~tag("City Builder")),
        "city_builder": tag("City Builder"),
        "rts": tag("RTS", "Real Time Strategy", "Real-Time Strategy"),
        "deckbuilder_strategy": and_(tag("Deckbuilding", "Deckbuilder"), tag("Strategy")),
    }
    return rules.get(facet, false())


class SQLCandidateRepository:
    """Bounded SQL reads plus immutable public writes, all caller-transaction owned."""

    def __init__(
        self,
        session: AsyncSession,
        inputs: RankingInputs,
        request: RunRequest,
        expected_encoder_version: str | None,
    ) -> None:
        self.session = session
        self.inputs = inputs
        self.request = request
        self.encoder_version = expected_encoder_version
        self.blocked = excluded_app_ids(inputs)

    async def load_sources(self, hashes: Iterable[str]) -> dict[str, CatalogFeatureData]:
        return await load_public_features(self.session, hashes)

    async def ensure(self, features: Iterable[CatalogFeatureData]) -> None:
        # Never commit: successful D3 generation may publish these PUBLIC rows;
        # failed generation rolls them back. D3 owns all private finalization.
        await ensure_public_features(self.session, features)

    async def fetch(self, query: RetrievalQuery) -> tuple[CatalogFeatureData, ...]:
        if not 1 <= query.limit <= 300 or not 0 <= query.offset <= 1200:
            raise ValueError("bounded catalog query required")
        statement = select(CatalogGame)
        owned = self.inputs.current_owned_app_ids
        if self.blocked:
            statement = statement.where(CatalogGame.app_id.not_in(self.blocked))
        if self.request.scope == "library":
            statement = statement.where(CatalogGame.app_id.in_(owned or ()))
        elif self.request.scope == "discovery":
            statement = statement.where(
                false() if owned is None else CatalogGame.app_id.not_in(owned)
            )
        attributes = or_(_tag_filter(*query.tags), *(facet_predicate(f) for f in query.facets))
        if query.kind == "vector":
            if len(query.vector) != 384:
                raise ValueError("vector retrieval requires 384 dimensions")
            statement = statement.where(
                CatalogGame.embedding.isnot(None),
                CatalogGame.canonical_input_hash.isnot(None),
                CatalogGame.embedding_input_hash == CatalogGame.canonical_input_hash,
                CatalogGame.embedding_encoder_version == self.encoder_version
                if self.encoder_version
                else false(),
            ).order_by(
                CatalogGame.embedding.cosine_distance(list(query.vector)), CatalogGame.app_id
            )
        elif query.kind == "attributes":
            statement = statement.where(attributes).order_by(
                (CatalogGame.positive + CatalogGame.negative).desc(), CatalogGame.app_id
            )
        elif query.kind == "backlog":
            statement = (
                statement.outerjoin(
                    OwnedGame,
                    and_(
                        OwnedGame.steam_id == self.inputs.profile_snapshot.profile.steam_id,
                        OwnedGame.app_id == CatalogGame.app_id,
                    ),
                )
                .where(CatalogGame.app_id.in_(owned or ()))
                .order_by(
                    case((attributes, 0), else_=1),
                    func.coalesce(OwnedGame.playtime_forever, 0),
                    CatalogGame.app_id,
                )
            )
        else:
            statement = statement.where(
                CatalogGame.app_id.not_in(owned) if owned else true(),
                CatalogGame.app_id.not_in(query.omit_app_ids) if query.omit_app_ids else true(),
            ).order_by(
                func.md5(literal(query.sampling_seed + ":") + cast(CatalogGame.app_id, Text)),
                (CatalogGame.positive + CatalogGame.negative).desc(),
                CatalogGame.app_id,
            )
        rows = await self.session.scalars(statement.limit(query.limit).offset(query.offset))
        return tuple(catalog_feature_from_game(row) for row in rows)
