from sqlalchemy import text

from tests.data.test_migrations import migration

TABLES = (
    "user_favourites",
    "user_favourite_passes",
    "user_favourite_shelf_skips",
    "user_favourite_duels",
)


async def _present(engine) -> set[str]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_name = ANY(:names)"),
            {"names": list(TABLES)},
        )
        return {row[0] for row in rows}


async def test_0025_downgrade_drops_the_four_tables_and_upgrade_restores_them(db_engine):
    assert await _present(db_engine) == set(TABLES)
    await migration(db_engine, "downgrade", "0024")
    assert await _present(db_engine) == set()
    await migration(db_engine, "upgrade", "head")
    assert await _present(db_engine) == set(TABLES)
    async with db_engine.connect() as conn:
        index = await conn.scalar(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = :name"),
            {"name": "uq_user_favourites_one_per_shelf"},
        )
    assert index is not None and "top_five" in index
