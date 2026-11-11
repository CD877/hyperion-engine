"""Every favourites write reports what it changed (spec §7.7), against real SQL."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from hyperion.catalog import encoder
from hyperion.favourites.consequence import NOT_SHAPING, Consequence, build_consequence
from hyperion.favourites.contracts import TOP_FIVE
from hyperion.favourites.service import declare, list_favourites, remove
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.recommender import retrieval
from hyperion.recommender.channels import RetrievalQuery
from tests.recommender.test_channels import IDENTITY, inputs, request
from tests.recommender.test_channels_sql import game

JRPG = 1  # the favourite under test; 2-4 are other JRPGs, 5 a withdrawn one
ROGUELIKE = 20  # a tag-only favourite; 21 and 22 share the tag
BARE = 30  # nothing the catalog can use
VECTOR = 40  # a verified vector and nothing else
AT = datetime(2026, 11, 11, tzinfo=UTC)


@pytest.fixture
async def games(db_factory):
    async with db_factory.begin() as db:
        db.add_all(game(n, {"JRPG": 10}) for n in range(1, 5))
        withdrawn = game(5, {"JRPG": 10})
        withdrawn.metadata_status = "withdrawn"
        db.add(withdrawn)
        db.add(game(6, {"Platformer": 10}))
        db.add_all(game(n, {"Roguelike": 10}) for n in (20, 21, 22))
        db.add(game(BARE))
        db.add(game(VECTOR, vector=[0.25] * 384))


@pytest.fixture
def verified(monkeypatch):
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: IDENTITY)


@pytest.fixture
def run(db_factory, account_generations):
    async def call(fn, *args, **kwargs):
        async with db_factory() as db:
            result = await fn(
                db, 101, *args, expected_auth_generation=account_generations[101], **kwargs
            )
            await db.commit()
            return result

    return call


@pytest.fixture
def library(db_factory, account_generations):
    """Make these catalog games the current complete library of account 101."""

    async def own(app_ids):
        async with db_factory.begin() as db:
            snapshot = LibraryMembershipSnapshot(
                id=uuid4(),
                steam_id=101,
                auth_generation=account_generations[101],
                revision=1,
                complete=True,
                include_played_free_games=True,
                game_count=len(app_ids),
                source_job_id=uuid4(),
                observed_at=AT,
            )
            db.add(snapshot)
            await db.flush()
            db.add_all(
                CurrentLibraryMembership(
                    steam_id=101,
                    auth_generation=account_generations[101],
                    app_id=app_id,
                    present=True,
                    revision=1,
                    last_seen_snapshot_id=snapshot.id,
                    reconciled_snapshot_id=snapshot.id,
                )
                for app_id in app_ids
            )

    return own


async def consequence(run, app_id, **flags) -> Consequence:
    return await run(build_consequence, app_id, **flags)


async def test_catalog_count_matches_attribute_query(run, db_factory, games):
    found = await consequence(run, JRPG)
    assert found.shapes and found.reason is None
    assert (found.property.kind, found.property.key) == ("facet", "jrpg")
    assert found.property.facet_id == "jrpg"
    async with db_factory() as db:
        repository = retrieval.SQLCandidateRepository(db, inputs(), request(), None)
        rows = await repository.fetch(
            RetrievalQuery("interest", "attributes", 300, facets=("jrpg",))
        )
    # The channel's own query for the same facet, less the favourite itself; it already
    # leaves the withdrawn row out.
    assert found.catalog_count == len([r for r in rows if r.app_id != JRPG]) == 3


async def test_library_count_uses_current_membership(run, library, games):
    # The favourite itself, a withdrawn JRPG and a non-JRPG are owned; only game 2 counts.
    await library([JRPG, 2, 5, 6])
    assert (await consequence(run, JRPG)).library_count == 1


async def test_library_count_is_unknown_without_a_complete_snapshot(run, games):
    found = await consequence(run, JRPG)
    assert found.catalog_count == 3 and found.library_count is None


async def test_tag_property_counts(run, library, games):
    await library([21])
    found = await consequence(run, ROGUELIKE)
    assert (found.property.kind, found.property.key) == ("tag", "roguelike")
    assert (found.property.label, found.property.facet_id) == ("Roguelike", None)
    assert (found.catalog_count, found.library_count) == (2, 1)


async def test_vector_only_has_no_counts(run, games, verified):
    found = await consequence(run, VECTOR)
    assert found.shapes and found.property.kind == "similar"
    assert found.catalog_count is None and found.library_count is None


async def test_no_anchor(run, games):
    found = await consequence(run, BARE)
    assert (found.shapes, found.property, found.reason) == (False, None, "no_anchor")
    assert found.catalog_count is None and found.library_count is None


async def test_unverified_vector_is_no_anchor(run, games):
    # No verified encoder in this process: the vector may not be used, and the game has
    # neither facet nor tag, so it shapes nothing.
    found = await consequence(run, VECTOR)
    assert found.shapes is False and found.reason == "no_anchor"


async def test_not_for_me_reason(run, db_factory, account_generations, games):
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=JRPG,
                enjoyment="not_for_me",
            )
        )
    found = await consequence(run, JRPG)
    assert (found.shapes, found.property, found.reason) == (False, None, "not_for_me")


async def test_already_and_still_elsewhere_flags(run, games):
    plain = await consequence(run, JRPG)
    assert plain.already is False and plain.still_elsewhere is False
    flagged = await consequence(run, JRPG, already=True, still_elsewhere=True)
    assert flagged.already and flagged.still_elsewhere
    assert flagged.shapes and flagged.property == plain.property


def test_not_shaping_is_a_plain_value():
    assert Consequence(False, None, None, None, False, False, None) == NOT_SHAPING


async def test_declare_reports_what_it_changed(run, library, games):
    await library([2])
    written = await run(declare, TOP_FIVE, JRPG)
    assert written.changed
    found = written.consequence
    assert found.shapes and found.property.key == "jrpg"
    assert (found.catalog_count, found.library_count) == (3, 1)
    assert found.already is False
    again = await run(declare, TOP_FIVE, JRPG)
    assert not again.changed and again.consequence.already and again.consequence.shapes


async def test_second_shelf_is_already_shaping(run, games):
    await run(declare, TOP_FIVE, JRPG)
    assert (await run(declare, "story", JRPG)).consequence.already


async def test_declare_without_an_anchor_reports_why(run, games):
    found = (await run(declare, TOP_FIVE, BARE)).consequence
    assert (found.shapes, found.reason) == (False, "no_anchor")


async def test_remove_reports_not_shaping(run, games):
    await run(declare, TOP_FIVE, JRPG)
    removed = await run(remove, TOP_FIVE, JRPG)
    assert removed.changed and removed.consequence == NOT_SHAPING
    absent = await run(remove, TOP_FIVE, JRPG)
    assert not absent.changed and absent.consequence == NOT_SHAPING


async def test_remove_from_one_shelf_keeps_shaping(run, games):
    await run(declare, TOP_FIVE, JRPG)
    await run(declare, "story", JRPG)
    kept = (await run(remove, TOP_FIVE, JRPG)).consequence
    assert kept.shapes and kept.still_elsewhere and kept.property.key == "jrpg"
    assert (await run(remove, "story", JRPG)).consequence == NOT_SHAPING


async def test_list_carries_each_entry_property_and_reason(
    run, db_factory, account_generations, games
):
    for app_id in (JRPG, ROGUELIKE, BARE, 2):
        await run(declare, TOP_FIVE, app_id)
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=2,
                enjoyment="not_for_me",
            )
        )
    entries = {entry.app_id: entry for entry in await run(list_favourites)}
    assert entries[JRPG].shapes and entries[JRPG].property.key == "jrpg"
    assert entries[ROGUELIKE].shapes and entries[ROGUELIKE].property.key == "roguelike"
    assert (entries[BARE].shapes, entries[BARE].property, entries[BARE].reason) == (
        False,
        None,
        "no_anchor",
    )
    assert (entries[2].shapes, entries[2].property, entries[2].reason) == (
        False,
        None,
        "not_for_me",
    )
