"""Declared favourites follow the same export and erasure lifecycle as every owner table."""

import json

from sqlalchemy import text

from hyperion.favourites.contracts import TOP_FIVE
from hyperion.favourites.service import declare, set_pass
from hyperion.models.catalog_game import CatalogGame
from hyperion.privacy.service import erase_user_data, export_user_data

TABLES = ("user_favourites", "user_favourite_passes")


async def seed(db_factory, generations) -> None:
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=n, name=f"Game {n}") for n in (1, 2))
    for owner in (101, 202):
        async with db_factory() as db:
            await declare(db, owner, TOP_FIVE, 1, expected_auth_generation=generations[owner])
            await set_pass(db, owner, 2, expected_auth_generation=generations[owner])
            await db.commit()


async def test_export_contains_favourites(db_factory, account_generations):
    await seed(db_factory, account_generations)
    async with export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        export = json.loads(b"".join([chunk async for chunk in stream]))
    (favourite,) = export["user_favourites"]
    assert (favourite["prompt_key"], favourite["app_id"], favourite["source"]) == (
        TOP_FIVE,
        1,
        "user_report",
    )
    assert [row["app_id"] for row in export["user_favourite_passes"]] == [2]
    assert "user_favourite_shelf_skips" in export and "user_favourite_duels" in export


async def test_erasure_removes_favourites(db_factory, account_generations, fake_redis):
    await seed(db_factory, account_generations)
    await erase_user_data(
        db_factory, fake_redis, 101, expected_auth_generation=account_generations[101]
    )
    async with db_factory() as db:
        for table in TABLES:
            assert await db.scalar(text(f"SELECT count(*) FROM {table} WHERE steam_id = 101")) == 0
            assert await db.scalar(text(f"SELECT count(*) FROM {table} WHERE steam_id = 202")) == 1
