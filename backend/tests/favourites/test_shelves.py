"""The hall-of-fame shelves: the dose, the chips, skips and the shelves read (spec §7.8)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from hyperion.evidence import EvidenceRef
from hyperion.favourites import service
from hyperion.favourites.contracts import SHELF_KEYS, TOP_FIVE
from hyperion.favourites.guess import Guess
from hyperion.favourites.service import (
    clear_shelf_skip,
    declare,
    remove,
    set_shelf_skip,
    shelves,
)
from hyperion.favourites.shelves import ShelfSuggestion, shelf_dose, shelf_suggestions
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.favourite import UserFavouriteShelfSkipRow


def pooled(app_id: int, hours: float | None, *basis: str) -> Guess:
    return Guess(app_id, f"Game {app_id}", hours, basis)  # type: ignore[arg-type]


NAMES = {n: f"Game {n}" for n in range(1, 12)}


def chips(key: str, **kwargs) -> tuple[ShelfSuggestion, ...]:
    base = {"nominations": (), "declared_top_five": (), "on_shelves": set(), "pool": ()}
    return shelf_suggestions(key, names=NAMES, **{**base, **kwargs})


def test_dose_is_first_three_open_in_order():
    assert shelf_dose(set(), set()) == SHELF_KEYS[:3]
    assert shelf_dose({"made_me_a_gamer", "comfort"}, set()) == (
        "first_time_again",
        "story",
        "world",
    )
    assert shelf_dose(set(), set(), size=1) == ("made_me_a_gamer",)
    # Fewer than three open: only those, and nothing when every shelf is settled.
    assert shelf_dose(set(SHELF_KEYS[:9]), set()) == ("changed_games",)
    assert shelf_dose(set(SHELF_KEYS[:5]), set(SHELF_KEYS[5:])) == ()


def test_skipped_hidden_from_dose():
    assert shelf_dose(set(), {"first_time_again"}) == ("made_me_a_gamer", "comfort", "story")
    assert shelf_dose({"made_me_a_gamer"}, {"first_time_again", "comfort"}) == (
        "story",
        "world",
        "hidden_gem",
    )


def test_suggestion_order():
    result = chips(
        "story",
        nominations=(9, 8),
        declared_top_five=(5, 6, 7),
        on_shelves={6},
        pool=(pooled(1, 100.0, "hours"), pooled(5, 90.0, "hours"), pooled(2, 80.0, "hours")),
        limit=10,
    )
    # Nominations, then top-five games not on a shelf, then the pool; no game twice.
    assert [s.app_id for s in result] == [9, 8, 5, 7, 1, 2]
    assert [s.nominated for s in result] == [True, True, False, False, False, False]
    # A top-five game that is also in the pool takes its observed fact from it.
    assert result[2] == ShelfSuggestion(5, "Game 5", ("hours",), False, 90.0)
    assert result[3] == ShelfSuggestion(7, "Game 7", (), False, None)


def test_at_most_three_by_default_and_no_duplicates():
    result = chips(
        "story",
        nominations=(1, 1),
        declared_top_five=(1, 2, 3, 4),
        pool=tuple(pooled(n, float(100 - n), "hours") for n in range(1, 8)),
    )
    assert [s.app_id for s in result] == [1, 2, 3]


def test_a_shelf_game_is_not_suggested_for_another_shelf():
    result = chips(
        "story",
        declared_top_five=(5, 6),
        on_shelves={5, 1},
        pool=(pooled(1, 100.0, "hours"), pooled(2, 50.0, "hours")),
    )
    assert [s.app_id for s in result] == [6, 2]


def test_a_game_without_a_name_is_left_out():
    result = shelf_suggestions(
        "story",
        nominations=(),
        declared_top_five=(5, 99),
        on_shelves=set(),
        pool=(),
        names={5: "Game 5"},
    )
    assert [s.app_id for s in result] == [5]


def test_proudest_prefers_completion_and_took_over_prefers_hours():
    pool = (
        pooled(1, 100.0, "hours"),
        pooled(2, 50.0, "completion_record", "hours"),
        pooled(3, None, "reported_completed"),
        pooled(4, 300.0, "enjoyed", "hours"),
    )
    assert [s.app_id for s in chips("story", pool=pool, limit=4)] == [1, 2, 3, 4]
    # Finished games first (hours descending, unknown last), then the rest as before.
    assert [s.app_id for s in chips("proudest", pool=pool, limit=4)] == [2, 3, 1, 4]
    # Played games first, longest first, then the rest.
    assert [s.app_id for s in chips("took_over", pool=pool, limit=4)] == [4, 1, 2, 3]


def test_the_two_shelf_preferences_also_reorder_top_five_games_and_keep_nominations_first():
    pool = (pooled(2, 50.0, "completion_record", "hours"),)
    result = chips(
        "proudest",
        nominations=(9,),
        declared_top_five=(7, 2),
        pool=pool,
        limit=3,
    )
    assert [s.app_id for s in result] == [9, 2, 7]


def test_suggestions_need_a_shelf_key():
    with pytest.raises(ValueError):
        chips(TOP_FIVE)
    with pytest.raises(ValueError):
        chips("not_a_shelf")


# --- Storage: skips and the shelves read, against real SQL ---------------------------------


@pytest.fixture
async def games(db_factory):
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=n, name=f"Game {n}") for n in range(1, 8))


@pytest.fixture
def run(db_factory, account_generations):
    """Run one service call in its own transaction as account 101."""

    async def call(fn, *args, **kwargs):
        async with db_factory() as db:
            result = await fn(
                db, 101, *args, expected_auth_generation=account_generations[101], **kwargs
            )
            await db.commit()
            return result

    return call


@pytest.fixture
def revision(db_factory):
    async def read() -> int:
        async with db_factory() as db:
            value = await db.scalar(
                select(UserDataVersion.state_revision).where(UserDataVersion.steam_id == 101)
            )
            return value or 0

    return read


async def skip_keys(db_factory) -> list[str]:
    async with db_factory() as db:
        return sorted(await db.scalars(select(UserFavouriteShelfSkipRow.prompt_key)))


async def test_answering_skipped_shelf_clears_skip(run, db_factory, games):
    await run(set_shelf_skip, "story")
    await run(set_shelf_skip, "comfort")
    assert await skip_keys(db_factory) == ["comfort", "story"]
    # Answering another shelf, or the top five, leaves a skip alone.
    await run(declare, "world", 3)
    await run(declare, TOP_FIVE, 1)
    assert await skip_keys(db_factory) == ["comfort", "story"]
    # Answering the skipped shelf deletes its skip in the same transaction.
    await run(declare, "story", 2)
    assert await skip_keys(db_factory) == ["comfort"]


async def test_skip_never_bumps_revision(run, revision, db_factory, games):
    assert (await run(set_shelf_skip, "story")).changed
    assert not (await run(set_shelf_skip, "story")).changed
    assert (await run(clear_shelf_skip, "story")).changed
    assert not (await run(clear_shelf_skip, "story")).changed
    await run(set_shelf_skip, "comfort")
    assert await revision() == 0
    assert await skip_keys(db_factory) == ["comfort"]
    # Answering that shelf moves the revision once, for the favourite and not for the skip.
    await run(declare, "comfort", 1)
    assert await revision() == 1
    assert await skip_keys(db_factory) == []


async def test_skipping_an_answered_shelf_changes_nothing(run, db_factory, games):
    await run(declare, "comfort", 1)
    assert not (await run(set_shelf_skip, "comfort")).changed
    assert await skip_keys(db_factory) == []
    # So removing the answer later does not hide the shelf.
    await run(remove, "comfort", 1)
    result = await run(shelves)
    assert result.skipped == () and [d.prompt_key for d in result.dose] == list(SHELF_KEYS[:3])


@pytest.mark.parametrize("key", [TOP_FIVE, "not_a_shelf"])
async def test_only_shelf_keys_can_be_skipped(run, db_factory, games, key):
    for write in (set_shelf_skip, clear_shelf_skip):
        with pytest.raises(ValueError):
            await run(write, key)
    assert await skip_keys(db_factory) == []


def trajectory(hours: dict[int, float]) -> tuple[EvidenceRef, ...]:
    return tuple(
        EvidenceRef(
            evidence_id=f"game_trajectory:{app_id}",
            kind="game_trajectory",
            source="steam",
            app_ids=(app_id,),
            observed_at=datetime(2026, 11, 1, tzinfo=UTC),
            sample_size=1,
            coverage=None,
            strength="limited",
            detail={"app_id": app_id, "name": f"Game {app_id}", "hours_total": value},
        )
        for app_id, value in hours.items()
    )


async def test_shelves_read_reports_answers_skips_and_the_next_dose(run, games, monkeypatch):
    evidence = trajectory({1: 600.0, 2: 500.0, 3: 400.0, 4: 300.0})

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return evidence

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    await run(declare, TOP_FIVE, 3)
    await run(declare, "story", 1)
    await run(set_shelf_skip, "comfort")
    result = await run(shelves)
    assert [(a.prompt_key, a.app_id, a.name) for a in result.answered] == [("story", 1, "Game 1")]
    assert result.skipped == ("comfort",)
    assert [d.prompt_key for d in result.dose] == [
        "made_me_a_gamer",
        "first_time_again",
        "world",
    ]
    first = result.dose[0].suggestions
    # The top-five game comes first; Game 1 is already on a shelf, so it is not offered again.
    assert [s.app_id for s in first] == [3, 2, 4]
    assert first[0].nominated is False and first[0].basis == ("hours",)
    assert first[0].hours_total == 400.0 and first[0].name == "Game 3"
    # took_over / proudest are not in this dose, so the order is the same on each shelf.
    assert [s.app_id for s in result.dose[2].suggestions] == [3, 2, 4]


async def test_shelves_read_without_history_still_offers_top_five_games(run, games):
    await run(declare, TOP_FIVE, 5)
    result = await run(shelves)
    assert [s.app_id for s in result.dose[0].suggestions] == [5]
    assert result.dose[0].suggestions[0].basis == ()
    assert result.dose[0].suggestions[0].hours_total is None


async def test_shelves_read_with_every_shelf_settled_has_no_dose(run, games):
    for index, key in enumerate(SHELF_KEYS[:5], start=1):
        await run(declare, key, index)
    for key in SHELF_KEYS[5:]:
        await run(set_shelf_skip, key)
    result = await run(shelves)
    assert result.dose == () and len(result.answered) == 5
    assert result.skipped == SHELF_KEYS[5:]
