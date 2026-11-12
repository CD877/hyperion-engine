"""Bounded canonical SQL repository with caller-owned public-feature writes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import cast as typing_cast

from sqlalchemy import Text, and_, case, cast, false, func, literal, or_, select, true
from sqlalchemy.dialects.postgresql import ARRAY, array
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
from hyperion.models.owned_game import OwnedGame
from hyperion.recommender.channels import RetrievalQuery, excluded_app_ids
from hyperion.recommender.contracts import RankingInputs, RunRequest


def _tag_filter(*names: str) -> ColumnElement[bool]:
    if not names:
        return false()
    return typing_cast(
        ColumnElement[bool],
        func.public.hyperion_catalog_tag_keys(CatalogGame.tags, type_=ARRAY(Text)).overlap(
            array([name.lower() for name in names], type_=Text).cast(ARRAY(Text))
        ),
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


def attribute_predicate(tags: Iterable[str], facets: Iterable[str]) -> ColumnElement[bool]:
    """Rows carrying any named tag or matching any named facet.

    The interest and backlog queries and the favourites consequence count share it, so
    the number shown after an answer is the number the channel's own query would reach.
    """
    return or_(_tag_filter(*tags), *(facet_predicate(f) for f in facets))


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

    async def load_apps(self, app_ids: Iterable[int]) -> dict[int, CatalogFeatureData]:
        """The current feature of each named catalog game; a withdrawn row is not returned."""
        wanted = sorted(set(app_ids))
        if not wanted:
            return {}
        rows = await self.session.scalars(
            select(CatalogGame).where(
                CatalogGame.app_id.in_(wanted), CatalogGame.metadata_status != "withdrawn"
            )
        )
        return {row.app_id: catalog_feature_from_game(row) for row in rows}

    async def fetch(self, query: RetrievalQuery) -> tuple[CatalogFeatureData, ...]:
        if not 1 <= query.limit <= 300 or not 0 <= query.offset <= 1200:
            raise ValueError("bounded catalog query required")
        # A withdrawn row (an invalidated IGDB-native PlayStation row kept for lineage) is
        # ineligible in every scope and platform.
        statement = select(CatalogGame).where(CatalogGame.metadata_status != "withdrawn")
        if self.request.context.platform == "playstation":
            statement = statement.where(
                or_(
                    CatalogGame.platforms.contains(["PS4"]), CatalogGame.platforms.contains(["PS5"])
                )
            )
        elif self.request.context.platform == "pc":
            statement = statement.where(CatalogGame.app_id > 0)
        owned = self.inputs.library_app_ids
        if self.blocked:
            statement = statement.where(CatalogGame.app_id.not_in(self.blocked))
        if query.omit_app_ids:
            # Rows the caller already holds (earlier pages of the channel, familiar firsts
            # for explore); every kind honours it so paging never refetches them.
            statement = statement.where(CatalogGame.app_id.not_in(query.omit_app_ids))
        if self.request.scope == "library":
            statement = statement.where(CatalogGame.app_id.in_(owned or ()))
        elif self.request.scope == "discovery":
            statement = statement.where(
                false()
                if self.inputs.current_owned_app_ids is None
                else CatalogGame.app_id.not_in(owned | self.inputs.uncertain_app_ids)
            )
        attributes = attribute_predicate(query.tags, query.facets)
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
            ).order_by(
                func.md5(literal(query.sampling_seed + ":") + cast(CatalogGame.app_id, Text)),
                (CatalogGame.positive + CatalogGame.negative).desc(),
                CatalogGame.app_id,
            )
        if self.request.context.platform in ("all", "playstation"):
            # Each provider gets inspected within the same bounded page; no invented
            # popularity or rank bonus. Steam-only ordering is unchanged. The PlayStation
            # scope needs it too: native rows have no Steam reviews, so once thousands of
            # Steam rows carry PS labels they would never reach a page of attribute results.
            native = CatalogGame.app_id < 0
            ordering = tuple(statement._order_by_clauses)
            statement = statement.order_by(None).order_by(
                func.row_number().over(partition_by=native, order_by=ordering), native.desc()
            )
        rows = await self.session.scalars(statement.limit(query.limit).offset(query.offset))
        return tuple(catalog_feature_from_game(row) for row in rows)
