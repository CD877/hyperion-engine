"""PlayStation-scope pages interleave native and Steam rows, as the all-platform scope does.

Attribute queries order by Steam review count, and a native row has none: once thousands of
Steam rows carry PS labels, native rows would never reach a page. No popularity bonus: the
two groups keep their own order and simply alternate.
"""

from __future__ import annotations

import pytest

from hyperion.recommender import retrieval
from hyperion.recommender.channels import RetrievalQuery
from hyperion.recommender.contracts import RunContext
from tests.recommender.test_channels import inputs, request
from tests.recommender.test_channels_sql import game


def repo(session, platform):
    return retrieval.SQLCandidateRepository(
        session,
        inputs(membership=frozenset()),
        request(scope="discovery", context=RunContext(platform=platform)),
        None,
    )


async def seed(session):
    flagged = []
    for i in range(1, 401):
        row = game(i, {"RPG": 1}, reviews=100_000 - i)
        row.platforms = ["PC", "PS4"]
        flagged.append(row)
    natives = []
    for i in (1, 2, 3):
        row = game(-i, {"RPG": 1}, f"Native {i}", reviews=0)
        row.catalog_id = f"playstation:native-{i}"
        row.platforms = ["PS4"]
        natives.append(row)
    session.add_all([*flagged, *natives])
    await session.flush()


async def test_native_rows_reach_the_first_playstation_page_among_400_flagged_steam_rows(
    db_session,
):
    await seed(db_session)
    query = RetrievalQuery("interest", "attributes", 300, tags=("RPG",))

    rows = await repo(db_session, "playstation").fetch(query)

    ids = [row.app_id for row in rows]
    assert len(ids) == 300 and {-1, -2, -3} <= set(ids)
    # Alternating, each group in its own order: no popularity bonus for either.
    assert ids[:6] == [-3, 1, -2, 2, -1, 3]  # natives tie on 0 reviews: app_id order
    assert [i for i in ids if i > 0] == list(range(1, 298))


async def test_the_pc_scope_and_the_playstation_scope_keep_their_own_filters(db_session):
    await seed(db_session)
    query = RetrievalQuery("interest", "attributes", 300, tags=("RPG",))
    pc = [row.app_id for row in await repo(db_session, "pc").fetch(query)]
    assert all(app > 0 for app in pc) and pc == list(range(1, 301))
    ps = [row.app_id for row in await repo(db_session, "playstation").fetch(query)]
    assert all(
        {"PS4", "PS5"} & set(row.platforms)
        for row in await repo(db_session, "playstation").fetch(query)
    )
    assert len(ps) == 300


@pytest.mark.parametrize("kind", ["attributes", "explore"])
async def test_native_rows_appear_in_every_query_kind(db_session, kind):
    await seed(db_session)
    query = RetrievalQuery(
        "interest" if kind == "attributes" else "explore",
        kind,
        300,
        tags=("RPG",),
        sampling_seed="seed",
    )
    ids = {row.app_id for row in await repo(db_session, "playstation").fetch(query)}
    assert {-1, -2, -3} <= ids
