"""Real indexed tag reads and migration lifecycle, without timing assertions."""

import json

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.schema import CreateIndex

from hyperion.models.catalog_game import CatalogGame
from hyperion.recommender.retrieval import _tag_filter
from tests.data.test_migrations import migration


async def test_selective_tag_read_uses_index_and_preserves_ordered_pages(db_session):
    # A missing index or a predicate that cannot use it restores the full-catalog scan.
    await db_session.execute(
        text("""
        INSERT INTO catalog_games (app_id, name, tags)
        SELECT n, 'Synthetic ' || n,
               CASE WHEN n IN (20, 200, 2000) THEN '{"Rare RPG": 1}'::jsonb
                    ELSE '{"Common": 1}'::jsonb END
        FROM generate_series(1, 5000) AS n
    """)
    )
    await db_session.execute(text("ANALYZE catalog_games"))
    query = select(CatalogGame.app_id).where(_tag_filter("RARE RPG")).order_by(CatalogGame.app_id)
    assert list((await db_session.scalars(query)).all()) == [20, 200, 2000]
    assert list((await db_session.scalars(query.limit(1).offset(1))).all()) == [200]
    compiled = query.compile(
        dialect=db_session.bind.dialect, compile_kwargs={"literal_binds": True}
    )
    plan = await db_session.scalar(text("EXPLAIN (FORMAT JSON) " + str(compiled)))

    def index_names(node):
        return [node.get("Index Name")] + [
            name for child in node.get("Plans", []) for name in index_names(child)
        ]

    assert "ix_catalog_tag_keys_gin" in index_names(plan[0]["Plan"])


@pytest.mark.parametrize(
    "value,names,want",
    [
        ({"RPG": 1}, ["rpg"], True),
        ({"RPG": None}, ["rpg"], True),
        ({"other": "RPG"}, ["rpg"], False),
        ({"other": {"RPG": 1}}, ["rpg"], False),
        ({"RPG": 1}, ["pg"], False),
        ({'A"B': 1}, ['a"b'], True),
        ({"\u00c9COLE": 1}, ["\u00e9cole"], True),
        ({"\u0391\u0392": 1}, ["\u03b1\u03b2"], True),
        ({"Stra\u00dfe": 1}, ["strasse"], False),
        ({"\u0130": 1}, ["i\u0307"], False),
        ({}, ["rpg"], False),
        (None, ["rpg"], False),
        ({"RPG": 1}, [], False),
    ],
)
async def test_normalized_tag_keys_preserve_exact_key_semantics(db_session, value, names, want):
    # Compare against the old SQL boundary, not Python casefold or JSON text matching.
    params = {"value": None if value is None else json.dumps(value), "names": names}
    old = (
        "EXISTS (SELECT 1 FROM jsonb_object_keys(CAST(:value AS jsonb)) AS k "
        "WHERE lower(k) = ANY(CAST(:names AS text[])))"
    )
    new = "public.hyperion_catalog_tag_keys(CAST(:value AS jsonb)) && CAST(:names AS text[])"
    row = (await db_session.execute(text(f"SELECT {old}, {new}"), params)).one()
    assert tuple(row) == (want, want)


@pytest.mark.parametrize("value", ["null", "[]", '"RPG"', "1"])
async def test_normalizer_keeps_non_object_error_boundary(db_session, value):
    for expression in (
        "EXISTS (SELECT 1 FROM jsonb_object_keys(CAST(:value AS jsonb)) AS k "
        "WHERE lower(k) = 'rpg')",
        "public.hyperion_catalog_tag_keys(CAST(:value AS jsonb)) && ARRAY['rpg']::text[]",
    ):
        with pytest.raises(DBAPIError) as error:
            async with db_session.begin_nested():
                await db_session.scalar(text("SELECT " + expression), {"value": value})
        assert error.value.orig.sqlstate == "22023"


async def test_empty_tag_request_does_not_expand_malformed_json(db_session):
    # Old SQLAlchemy empty-IN is FALSE before key expansion, even for nonobjects.
    for value in ("null", "[]", '"RPG"', "1"):
        assert (
            await db_session.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM jsonb_object_keys(CAST(:value AS jsonb)) AS k "
                    "WHERE lower(k) IN (NULL) AND (1 != 1))"
                ),
                {"value": value},
            )
            is False
        )
    assert await db_session.scalar(select(_tag_filter())) is False


async def test_tag_index_0012_upgrade_downgrade_reupgrade_preserves_catalog(db_engine, db_factory):
    await migration(db_engine, "downgrade", "0012")
    async with db_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO catalog_games (app_id,name,tags) VALUES (10,'Original','{\"RPG\": 1}')"
            )
        )
        before = await conn.scalar(text("SELECT to_jsonb(c) FROM catalog_games c WHERE app_id=10"))
    for cycle in range(2):
        await migration(db_engine, "upgrade", "head")
        async with db_engine.connect() as conn:
            assert await conn.scalar(text("SELECT version_num FROM alembic_version")) == "0022"
            assert (
                await conn.scalar(
                    text(
                        "SELECT to_jsonb(c) - 'catalog_id' - 'playstation_catalog_id' "
                        "- 'platforms' - 'store_links' - 'metadata_checked_at' "
                        "- 'metadata_outcome' FROM catalog_games c WHERE app_id=10"
                    )
                )
                == before
            )
            assert await conn.scalar(
                text("SELECT to_regclass('public.ix_catalog_tag_keys_gin') IS NOT NULL")
            )
            index = next(
                i for i in CatalogGame.__table__.indexes if i.name == "ix_catalog_tag_keys_gin"
            )
            expected_ddl = str(CreateIndex(index).compile(dialect=conn.dialect))
            actual_ddl = await conn.scalar(
                text("SELECT pg_get_indexdef('public.ix_catalog_tag_keys_gin'::regclass)")
            )
            assert actual_ddl.replace("public.", "") == expected_ddl.replace("public.", "")
            assert (
                await conn.scalar(
                    text(
                        "SELECT opc.opcname FROM pg_index i JOIN pg_opclass opc "
                        "ON opc.oid=i.indclass[0] "
                        "WHERE i.indexrelid='public.ix_catalog_tag_keys_gin'::regclass"
                    )
                )
                == "array_ops"
            )
            flags = (
                await conn.execute(
                    text(
                        "SELECT provolatile::text,proparallel::text,proisstrict FROM pg_proc "
                        "WHERE oid='public.hyperion_catalog_tag_keys(jsonb)'::regprocedure"
                    )
                )
            ).one()
            assert tuple(flags) == ("i", "s", False)
            assert await conn.scalar(
                text(
                    "SELECT public.hyperion_catalog_tag_keys(tags) FROM catalog_games "
                    "WHERE app_id=10"
                )
            ) == ["rpg"]
        if cycle == 0:
            await migration(db_engine, "downgrade", "0012")
            async with db_engine.connect() as conn:
                assert (
                    await conn.scalar(text("SELECT to_regclass('public.ix_catalog_tag_keys_gin')"))
                    is None
                )
                assert (
                    await conn.scalar(
                        text("SELECT to_regprocedure('public.hyperion_catalog_tag_keys(jsonb)')")
                    )
                    is None
                )
                assert (
                    await conn.scalar(
                        text("SELECT to_jsonb(c) FROM catalog_games c WHERE app_id=10")
                    )
                    == before
                )
