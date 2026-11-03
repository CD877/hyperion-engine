"""Each page of a channel skips the titles that channel has already returned.

Nine anchors whose neighbourhoods overlap (the real library: lifetime plus eight
interest anchors around the same fighters) used to refetch the same rows page after
page; after four pages a spec gave up, the channel returned under half its quota and
reported its budget exhausted although the pool was untouched.
"""

from __future__ import annotations

from tests.recommender.test_channels import V1, Repository, feature, inputs, run, source


def _anchor_vector(i: int) -> tuple[float, ...]:
    # Distinct vectors that all rank the V1 rows first, so every anchor sees one pool.
    vector = [0.0] * 384
    vector[0] = 1.0
    vector[1 + i] = 0.05
    return tuple(vector)


async def test_overlapping_anchors_fill_the_channel_without_refetching_the_same_rows():
    played = tuple(feature(100 + i, (f"Tag {i}",), _anchor_vector(i)) for i in range(8))
    rows = [feature(i, ("Other",), V1) for i in range(1, 201)]
    repo = Repository(rows, played)
    result = await run(repo, inputs(tuple(source(f) for f in played), membership=frozenset()))
    assert len([a for a in result.affinity.anchors if a.source != "recent"]) == 9
    familiar = result.coverage["familiar"]
    # More slots than the pool of 200 across nine specs: the pool runs out, not the budget.
    assert familiar.requested > 200
    assert familiar.returned == 200
    assert not familiar.exhausted
    assert "familiar_retrieval_budget_exhausted" not in result.notes
    assert result.diagnostics.retrieval_queries <= 140
    assert result.diagnostics.inspected_rows <= 1200
    assert len({c.app_id for c in result.candidates}) >= 200
    # Later pages of the channel omit everything it returned before.
    pages = [q for q in repo.queries if q.channel == "familiar"]
    assert pages[0].omit_app_ids == frozenset()
    assert all(q.offset == 0 for q in pages)
    assert max(len(q.omit_app_ids) for q in pages) >= 150
