"""Declare, remove, pass, list, search and guess against real SQL (spec §7.3-§7.5)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, text

from hyperion.evidence import EvidenceRef
from hyperion.favourites import service
from hyperion.favourites.contracts import TOP_FIVE
from hyperion.favourites.service import (
    FavouriteNotForMe,
    TopFiveFull,
    clear_pass,
    declare,
    guesses,
    list_favourites,
    load_declared,
    remove,
    search,
    set_pass,
)
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.favourite import UserFavouritePassRow, UserFavouriteRow
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.preferences.service import UnknownCatalogGame

NATIVE = -7
WITHDRAWN = 90


@pytest.fixture
async def games(db_factory):
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=n, name=f"Game {n}") for n in range(1, 8))
        # A real native row always carries its PlayStation catalog identity.
        db.add(
            CatalogGame(
                app_id=NATIVE,
                name="Native Game",
                metadata_status="ready",
                catalog_id="playstation:native-game",
            )
        )
        db.add(CatalogGame(app_id=WITHDRAWN, name="Gone Game", metadata_status="withdrawn"))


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


async def rows(db_factory, model=UserFavouriteRow):
    async with db_factory() as db:
        return (await db.scalars(select(model))).all()


async def test_declare_bumps_state_revision_once(run, revision, games):
    first = await run(declare, TOP_FIVE, 1)
    assert first.changed and await revision() == 1
    second = await run(declare, TOP_FIVE, 1)
    assert not second.changed and await revision() == 1


async def test_remove_absent_is_noop(run, revision, games):
    result = await run(remove, TOP_FIVE, 1)
    assert not result.changed and await revision() == 0


async def test_pass_never_bumps(run, revision, db_factory, games):
    # Shelf skips arrive in ticket 2; they share this rule and are tested there.
    assert (await run(set_pass, 1)).changed
    assert not (await run(set_pass, 1)).changed
    assert (await run(clear_pass, 1)).changed
    assert not (await run(clear_pass, 1)).changed
    await run(set_pass, 2)
    assert await revision() == 0
    assert [r.app_id for r in await rows(db_factory, UserFavouritePassRow)] == [2]


async def test_sixth_top_five_conflicts(run, revision, db_factory, games):
    for app_id in range(1, 6):
        await run(declare, TOP_FIVE, app_id)
    with pytest.raises(TopFiveFull):
        await run(declare, TOP_FIVE, 6)
    assert len(await rows(db_factory)) == 5 and await revision() == 5
    # A game already in the five is not a sixth.
    assert not (await run(declare, TOP_FIVE, 3)).changed


async def test_shelf_put_replaces(run, revision, db_factory, games):
    await run(declare, "story", 1)
    result = await run(declare, "story", 2)
    assert result.changed
    held = await rows(db_factory)
    assert [(r.prompt_key, r.app_id) for r in held] == [("story", 2)]
    assert await revision() == 2


async def test_not_for_me_conflicts(run, revision, db_factory, account_generations, games):
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=1,
                enjoyment="not_for_me",
            )
        )
    with pytest.raises(FavouriteNotForMe):
        await run(declare, TOP_FIVE, 1)
    assert await rows(db_factory) == [] and await revision() == 0


@pytest.mark.parametrize("app_id", [999, WITHDRAWN])
async def test_unknown_and_withdrawn_404(run, revision, db_factory, games, app_id):
    for write in (declare, set_pass):
        args = (TOP_FIVE, app_id) if write is declare else (app_id,)
        with pytest.raises(UnknownCatalogGame):
            await run(write, *args)
    assert await rows(db_factory) == [] and await revision() == 0


async def test_native_row_declares(run, games):
    assert (await run(declare, TOP_FIVE, NATIVE)).changed
    assert [d.app_id for d in await run(load_declared)] == [NATIVE]
    assert [e.app_id for e in await run(list_favourites)] == [NATIVE]


async def test_remove_from_one_prompt_keeps_anchor(run, games):
    await run(declare, TOP_FIVE, 1)
    await run(declare, "story", 1)
    await run(remove, TOP_FIVE, 1)
    declared = await run(load_declared)
    assert [(d.app_id, d.prompt_keys) for d in declared] == [(1, ("story",))]


async def test_load_declared_orders_by_declared_at_then_id(run, db_factory, games):
    for app_id in (3, 1, 2):
        await run(declare, TOP_FIVE, app_id)
    declared = await run(load_declared)
    # Written in separate transactions, so declared_at differs and the order follows it.
    assert [d.app_id for d in declared] == [3, 1, 2]


async def test_list_marks_not_for_me(run, db_factory, account_generations, games):
    await run(declare, TOP_FIVE, 1)
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=1,
                enjoyment="not_for_me",
            )
        )
    (entry,) = await run(list_favourites)
    assert entry.app_id == 1 and entry.prompt_keys == (TOP_FIVE,)
    assert entry.shapes is False and entry.reason == "not_for_me"


async def test_withdrawn_favourite_is_skipped_everywhere(run, db_factory, games):
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    async with db_factory.begin() as db:
        await db.execute(
            text("UPDATE catalog_games SET metadata_status = 'withdrawn' WHERE app_id = 2")
        )
    assert [d.app_id for d in await run(load_declared)] == [1]
    assert [e.app_id for e in await run(list_favourites)] == [1]
    # The row itself stays, so a later un-withdrawal restores it.
    assert len(await rows(db_factory)) == 2


async def test_search_min_length_and_limit(db_factory, games):
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=100 + n, name=f"Search Hit {n:02d}") for n in range(15))
        db.add(CatalogGame(app_id=200, name="Search Hit Withdrawn", metadata_status="withdrawn"))
        db.add(CatalogGame(app_id=201, name="100% Orange Juice"))
        db.add(CatalogGame(app_id=202, name="1000 Orange Juice"))
        db.add(CatalogGame(app_id=203, name="Snake_Case"))
        db.add(CatalogGame(app_id=204, name="SnakeXCase"))
    async with db_factory() as db:
        hits = await search(db, "search hit")
        assert len(hits) == 10 and 200 not in {h.app_id for h in hits}
        assert [h.name for h in await search(db, "100%")] == ["100% Orange Juice"]
        assert [h.name for h in await search(db, "snake_c")] == ["Snake_Case"]
        # Exact match first, then shorter names, then the lower id.
        ordered = await search(db, "search hit 00")
        assert [h.app_id for h in ordered] == [100]
        assert [h.app_id for h in await search(db, "Game ")][:3] == [1, 2, 3]
        with pytest.raises(ValueError):
            await search(db, "a")


def refs_with_hours(hours: dict[int, float]) -> tuple[EvidenceRef, ...]:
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


async def test_guesses_fill_open_slots(run, games, monkeypatch):
    evidence = refs_with_hours({1: 600.0, 2: 500.0, 3: 400.0, 4: 300.0, 5: 200.0, 6: 100.0})

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return evidence

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, 2)
    result = await run(guesses)
    assert [g.app_id for g in result.guesses] == [3, 4, 5] and result.has_history
    await run(remove, TOP_FIVE, 1)
    result = await run(guesses)
    assert [g.app_id for g in result.guesses] == [1, 3, 4, 5]
    await run(set_pass, 1)
    assert [g.app_id for g in (await run(guesses)).guesses] == [3, 4, 5, 6]


async def test_guesses_without_snapshot(run, games):
    result = await run(guesses)
    assert result.guesses == () and result.has_history is False


async def test_has_history_is_false_for_a_snapshot_of_zero_games(run, games, monkeypatch):
    # A synced library of zero games still builds a profile snapshot, but its pool is empty.
    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return ()

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    result = await run(guesses)
    assert result.guesses == () and result.has_history is False


async def test_has_history_is_false_when_nothing_in_the_snapshot_can_be_guessed(
    run, db_factory, account_generations, games, monkeypatch
):
    # Game 1 is Not for me, game 2 is withdrawn from the catalog, game 3 has no hours or record.
    evidence = refs_with_hours({1: 600.0, WITHDRAWN: 500.0, 3: 0.0})
    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_generations[101],
                app_id=1,
                enjoyment="not_for_me",
            )
        )

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return evidence

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    result = await run(guesses)
    assert result.guesses == () and result.has_history is False


async def test_has_history_stays_true_after_every_guess_is_answered(run, games, monkeypatch):
    evidence = refs_with_hours({1: 600.0, 2: 500.0, 3: 400.0})

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return evidence

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    await run(declare, TOP_FIVE, 1)
    await run(set_pass, 2)
    await run(set_pass, 3)
    result = await run(guesses)
    assert result.guesses == () and result.has_history is True


async def test_has_history_stays_true_when_the_top_five_is_full(run, games, monkeypatch):
    evidence = refs_with_hours({1: 600.0, 6: 100.0})

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return evidence

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    for app_id in range(1, 6):
        await run(declare, TOP_FIVE, app_id)
    result = await run(guesses)
    assert result.guesses == () and result.has_history is True


async def test_passing_a_game_leaves_its_edition_sibling_to_guess(
    run, db_factory, games, monkeypatch
):
    # The exclusion still applies before the one-per-edition choice, as it did before.
    async with db_factory.begin() as db:
        db.add(CatalogGame(app_id=301, name="Stellar Quest"))
        db.add(CatalogGame(app_id=302, name="Stellar Quest Definitive Edition"))
    evidence = refs_with_hours({301: 900.0, 302: 800.0})

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return evidence

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    assert [g.app_id for g in (await run(guesses)).guesses] == [301]
    await run(set_pass, 301)
    result = await run(guesses)
    assert [g.app_id for g in result.guesses] == [302] and result.has_history is True


async def test_no_account_context_leaks_between_accounts(
    run, db_factory, account_generations, games
):
    await run(declare, TOP_FIVE, 1)
    async with db_factory() as db:
        other = await load_declared(db, 202, expected_auth_generation=account_generations[202])
        assert other == ()
        total = await db.scalar(select(func.count()).select_from(UserFavouriteRow))
        assert total == 1


async def test_load_declared_carries_the_catalog_name(run, games):
    await run(declare, TOP_FIVE, 1)
    await run(declare, TOP_FIVE, NATIVE)
    declared = await run(load_declared)
    assert {d.app_id: d.name for d in declared} == {1: "Game 1", NATIVE: "Native Game"}
