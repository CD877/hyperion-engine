"""A facet anchor retrieves by vector when it has one and by its facet otherwise."""

from __future__ import annotations

from dataclasses import replace

from hyperion.recommender import channels
from tests.recommender.test_channels import (
    IDENTITY,
    V1,
    V2,
    Repository,
    feature,
    inputs,
    request,
    run,
    source,
)


def _with_facets(f, facets):
    return replace(f, facets=tuple(facets))


async def test_facet_anchor_vector_query_reaches_the_subgenre():
    civ = [
        _with_facets(feature(1, ("4X",), V2), ("4x",)),
        _with_facets(feature(2, ("4X",), V2), ("4x",)),
    ]
    action = [feature(10 + i, ("Action",), V1) for i in range(6)]
    played = tuple(civ + action)
    rows = [_with_facets(feature(20, ("4X",), V2), ("4x",)), feature(21, ("Action",), V1)]
    repo = Repository(rows, played)
    result = await run(repo, inputs(tuple(source(f) for f in played), membership=frozenset()))
    facet_anchor = next(a for a in result.affinity.anchors if a.facets == ("4x",))
    assert facet_anchor.embedding == V2
    assert any(q.kind == "vector" and q.vector == V2 for q in repo.queries)
    assert 20 in {c.app_id for c in result.candidates}


async def test_facet_anchor_without_a_vector_retrieves_by_facet_attribute():
    civ = [_with_facets(feature(1, ("4X",)), ("4x",)), _with_facets(feature(2, ("4X",)), ("4x",))]
    played = tuple(civ)
    rows = [_with_facets(feature(20, ("Strategy",)), ("4x",)), feature(21, ("Action",))]
    repo = Repository(rows, played)
    result = await channels.retrieve_from_repository(
        repo,
        inputs(tuple(source(f) for f in played), membership=frozenset()),
        request(),
        expected_encoder_version=IDENTITY,
    )
    assert any(q.kind == "attributes" and q.facets == ("4x",) for q in repo.queries)
    strategy = next(c for c in result.candidates if c.app_id == 20)
    assert "familiar" in strategy.channels
    # The Action title can only arrive through explore, never through the facet anchor.
    action = next((c for c in result.candidates if c.app_id == 21), None)
    assert action is None or action.channels == ("explore",)
