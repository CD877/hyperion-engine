"""Storage rules of spec 7.3: keys, checks, cascade and the revision helper."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from hyperion.data_versions import bump_state_revision
from hyperion.favourites.contracts import PROMPT_KEYS, SHELF_KEYS, TOP_FIVE, TOP_FIVE_LIMIT
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.favourite import (
    UserFavouriteDuelRow,
    UserFavouritePassRow,
    UserFavouriteRow,
    UserFavouriteShelfSkipRow,
)

NOW = datetime(2026, 11, 11, 12, tzinfo=UTC)


@pytest.fixture
async def games(db_factory):
    async with db_factory.begin() as db:
        db.add_all([CatalogGame(app_id=n, name=f"Game {n}") for n in range(1, 8)])


def _fav(generation, app_id, prompt_key, **extra):
    return UserFavouriteRow(
        steam_id=101,
        auth_generation=generation,
        app_id=app_id,
        prompt_key=prompt_key,
        **extra,
    )


def test_prompt_keys_are_top_five_then_ten_shelves():
    assert TOP_FIVE == "top_five" and TOP_FIVE_LIMIT == 5
    assert len(SHELF_KEYS) == 10
    assert SHELF_KEYS[0] == "made_me_a_gamer" and SHELF_KEYS[-1] == "changed_games"
    assert (TOP_FIVE, *SHELF_KEYS) == PROMPT_KEYS


async def test_shelf_holds_one_game(db_factory, account_generations, games):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add(_fav(generation, 1, "story"))
    with pytest.raises(IntegrityError):
        async with db_factory.begin() as db:
            db.add(_fav(generation, 2, "story"))


async def test_top_five_allows_many(db_factory, account_generations, games):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add_all([_fav(generation, n, TOP_FIVE) for n in range(1, 6)])
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(UserFavouriteRow)) == 5


async def test_one_game_on_several_prompts(db_factory, account_generations, games):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add_all([_fav(generation, 1, TOP_FIVE), _fav(generation, 1, "story")])


async def test_bad_prompt_key_rejected(db_factory, account_generations, games):
    with pytest.raises(IntegrityError):
        async with db_factory.begin() as db:
            db.add(_fav(account_generations[101], 1, "best_with_friends"))


async def test_source_is_user_report(db_factory, account_generations, games):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add(_fav(generation, 1, TOP_FIVE))
    async with db_factory() as db:
        row = await db.get(UserFavouriteRow, (101, TOP_FIVE, 1))
        assert row is not None and row.source == "user_report" and row.declared_at is not None
    with pytest.raises(IntegrityError):
        async with db_factory.begin() as db:
            db.add(_fav(generation, 2, TOP_FIVE, source="guess"))


async def test_duel_order_checked(db_factory, account_generations, games):
    common = {"steam_id": 101, "auth_generation": account_generations[101]}
    for low, high in ((2, 2), (3, 2)):
        with pytest.raises(IntegrityError):
            async with db_factory.begin() as db:
                db.add(
                    UserFavouriteDuelRow(**common, low_app_id=low, high_app_id=high, choice="low")
                )
    with pytest.raises(IntegrityError):
        async with db_factory.begin() as db:
            db.add(UserFavouriteDuelRow(**common, low_app_id=1, high_app_id=2, choice="tie"))
    async with db_factory.begin() as db:
        db.add(UserFavouriteDuelRow(**common, low_app_id=1, high_app_id=2, choice="neither"))


async def test_shelf_skip_and_pass_keys(db_factory, account_generations, games):
    common = {"steam_id": 101, "auth_generation": account_generations[101]}
    async with db_factory.begin() as db:
        db.add_all(
            [
                UserFavouritePassRow(**common, app_id=1),
                UserFavouriteShelfSkipRow(**common, prompt_key="comfort"),
            ]
        )
    with pytest.raises(IntegrityError):
        async with db_factory.begin() as db:
            db.add(UserFavouriteShelfSkipRow(**common, prompt_key="top_five_typo"))


async def test_rows_cascade_on_account_delete(db_factory, account_generations, games):
    from sqlalchemy import delete

    from hyperion.auth.models import User

    common = {"steam_id": 101, "auth_generation": account_generations[101]}
    async with db_factory.begin() as db:
        db.add_all(
            [
                UserFavouriteRow(**common, app_id=1, prompt_key=TOP_FIVE),
                UserFavouritePassRow(**common, app_id=2),
                UserFavouriteShelfSkipRow(**common, prompt_key="soundtrack"),
                UserFavouriteDuelRow(**common, low_app_id=1, high_app_id=2, choice="high"),
            ]
        )
    async with db_factory.begin() as db:
        await db.execute(delete(User).where(User.steam_id == 101))
    async with db_factory() as db:
        for model in (
            UserFavouriteRow,
            UserFavouritePassRow,
            UserFavouriteShelfSkipRow,
            UserFavouriteDuelRow,
        ):
            assert await db.scalar(select(func.count()).select_from(model)) == 0, model


async def test_bump_state_revision_increments_once(db_factory, account_generations):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        first = await bump_state_revision(db, 101, expected_auth_generation=generation)
    async with db_factory.begin() as db:
        second = await bump_state_revision(db, 101, expected_auth_generation=generation)
        assert (await db.get(UserDataVersion, 101)).state_revision == second
    assert (first, second) == (1, 2)
