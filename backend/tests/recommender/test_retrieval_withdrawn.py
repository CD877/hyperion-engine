"""A withdrawn catalog row is ineligible for every retrieval scope and platform."""

from __future__ import annotations

import pytest

from hyperion.recommender import retrieval
from hyperion.recommender.channels import RetrievalQuery
from hyperion.recommender.contracts import RunContext
from tests.recommender.test_channels import inputs, request
from tests.recommender.test_channels_sql import game


@pytest.mark.parametrize("platform", ["all", "pc", "playstation"])
async def test_withdrawn_row_is_never_fetched(db_session, platform):
    ready = game(1, {"RPG": 1}, "Ready")
    minimal = game(2, {"RPG": 1}, "Minimal")
    minimal.metadata_status = "minimal"
    withdrawn = game(3, {"RPG": 1}, "Withdrawn")
    withdrawn.metadata_status = "withdrawn"
    for row in (ready, minimal, withdrawn):
        row.platforms = ["PC", "PS4"]
    db_session.add_all([ready, minimal, withdrawn])
    await db_session.flush()
    data = inputs(membership=frozenset())
    repo = retrieval.SQLCandidateRepository(
        db_session,
        data,
        request(scope="discovery", context=RunContext(platform=platform)),
        None,
    )
    rows = await repo.fetch(RetrievalQuery("interest", "attributes", 10, tags=("RPG",)))
    assert {row.app_id for row in rows} == {1, 2}


async def test_withdrawn_native_row_labelled_ps4_leaves_the_playstation_scope(db_session):
    native = game(-5, {"RPG": 1}, "Native")
    native.platforms = ["PS4"]
    native.metadata_status = "withdrawn"
    db_session.add(native)
    await db_session.flush()
    repo = retrieval.SQLCandidateRepository(
        db_session,
        inputs(membership=frozenset()),
        request(scope="discovery", context=RunContext(platform="playstation")),
        None,
    )
    assert not await repo.fetch(RetrievalQuery("interest", "attributes", 10, tags=("RPG",)))
