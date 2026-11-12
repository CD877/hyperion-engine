"""What a favourites write changed for suggestions (spec §7.7), as structure only.

The backend says whether a favourite shapes suggestions, through which property and how
many catalog and library games share it; the sentences are the frontend's
(`lib/favourites.ts`), so no number or claim is written twice.

A favourite shapes suggestions through the same one property the interest channel queries
(`favourites.anchor.favourite_property`): its curated subgenre, else its tag, else, with
neither, a verified vector alone. The counts are for the named property only; a
vector-only favourite has no property to count, so it reports none.

The library count is the current Steam library (a complete snapshot's present rows) because
the connected-history projection is the heavy profile loader, and a read after every answer
must stay light. A console-only owner sees a lower figure than their whole library; None
says there is no complete Steam snapshot to count in.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog import encoder
from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.catalog.store import catalog_feature_from_game
from hyperion.favourites.anchor import FavouriteProperty, favourite_anchor, favourite_property
from hyperion.models.catalog_game import CatalogGame
from hyperion.preferences.service import list_game_states
from hyperion.profile.service import current_membership
from hyperion.recommender.retrieval import attribute_predicate
from hyperion.recommender.tag_idf import get_tag_idf

NO_ANCHOR = "no_anchor"
NOT_FOR_ME = "not_for_me"


@dataclass(frozen=True)
class Consequence:
    shapes: bool
    # The one property the favourite shapes suggestions through; None when it shapes none.
    property: FavouriteProperty | None
    # Other catalog / library games sharing that property; None for a vector-only favourite
    # and, for the library, when there is no complete Steam snapshot.
    catalog_count: int | None
    library_count: int | None
    # The game was already a favourite (under another shelf) before this write.
    already: bool
    # A removal left the game on another shelf, so it still shapes suggestions.
    still_elsewhere: bool
    # Why a kept favourite shapes nothing: "no_anchor" or "not_for_me".
    reason: str | None


NOT_SHAPING = Consequence(False, None, None, None, False, False, None)


def shaping(
    feature: CatalogFeatureData,
    *,
    not_for_me: bool,
    tag_idf: Mapping[str, float],
    expected_encoder_version: str | None,
) -> tuple[FavouriteProperty | None, str | None]:
    """The property a favourite shapes through, else why it shapes nothing."""
    if not_for_me:
        return None, NOT_FOR_ME
    anchor = favourite_anchor(
        feature, tag_idf=tag_idf, expected_encoder_version=expected_encoder_version
    )
    if anchor is None:
        return None, NO_ANCHOR
    return favourite_property(anchor), None


async def _count_sharing(
    session: AsyncSession, prop: FavouriteProperty, app_id: int, within: frozenset[int] | None
) -> int:
    tags, facets = ((), (prop.key,)) if prop.facet_id else ((prop.key,), ())
    statement = (
        select(func.count())
        .select_from(CatalogGame)
        .where(
            CatalogGame.metadata_status != "withdrawn",
            CatalogGame.app_id != app_id,
            attribute_predicate(tags, facets),
        )
    )
    if within is not None:
        statement = statement.where(CatalogGame.app_id.in_(sorted(within)))
    return int(await session.scalar(statement) or 0)


async def build_consequence(
    session: AsyncSession,
    steam_id: int,
    app_id: int,
    *,
    expected_auth_generation: UUID,
    already: bool = False,
    still_elsewhere: bool = False,
) -> Consequence:
    """The consequence of the favourite ``app_id`` as the catalog and the account stand now."""
    row = await session.scalar(
        select(CatalogGame).where(
            CatalogGame.app_id == app_id, CatalogGame.metadata_status != "withdrawn"
        )
    )
    if row is None:
        return NOT_SHAPING
    states = await list_game_states(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    state = states.get(app_id)
    prop, reason = shaping(
        catalog_feature_from_game(row),
        not_for_me=state is not None and state.enjoyment == "not_for_me",
        tag_idf=await get_tag_idf(session),
        expected_encoder_version=encoder.verified_encoder_version(),
    )
    if prop is None:
        return Consequence(False, None, None, None, already, still_elsewhere, reason)
    if prop.kind == "similar":
        return Consequence(True, prop, None, None, already, still_elsewhere, None)
    membership = await current_membership(session, steam_id, expected_auth_generation)
    return Consequence(
        True,
        prop,
        await _count_sharing(session, prop, app_id, None),
        None if membership is None else await _count_sharing(session, prop, app_id, membership),
        already,
        still_elsewhere,
        None,
    )
