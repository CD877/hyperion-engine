"""Catalog IDF selects the fingerprint and interest anchors used by retrieval.

The profile page already projects affinity with catalog IDF; ranking must use the
same selection, or a player whose distinctive tags are outnumbered by ubiquitous
ones (Action on every title, Fighting on a few) never sees them in retrieval.
"""

from __future__ import annotations

import pytest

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

GENERIC = tuple(f"Generic {i:02d}" for i in range(16))
IDF = {**{tag: 0.3 for tag in GENERIC}, "Fighting": 3.0}


def _sources():
    fighters = [feature(10, (*GENERIC, "Fighting"), V1), feature(11, (*GENERIC, "Fighting"), V1)]
    others = [feature(12 + i, GENERIC, V2) for i in range(3)]
    return tuple(fighters + others)


def _interest(result: channels.RetrievalResult) -> list[str]:
    return [a.tags[0] for a in result.affinity.anchors if a.source == "interest"]


async def test_catalog_idf_selects_distinctive_tags_without_reweighting():
    played = _sources()
    data = inputs(tuple(source(f) for f in played))
    rows = [feature(20, ("Fighting",), V1), feature(21, GENERIC, V2)]
    plain = await run(Repository(rows, played), data)
    weighted = await channels.retrieve_from_repository(
        Repository(rows, played),
        data,
        request(),
        expected_encoder_version=IDENTITY,
        tag_idf=IDF,
    )
    # Raw support: sixteen ubiquitous tags outrank the two-title distinctive one.
    assert "Fighting" not in plain.affinity.genre_fingerprint
    assert "Fighting" not in _interest(plain)
    # Catalog IDF selects it first for both the fingerprint and the interest anchors.
    assert next(iter(weighted.affinity.genre_fingerprint)) == "Fighting"
    assert _interest(weighted)[0] == "Fighting"
    # Selection only: the weight stays the normalised observed support share.
    assert weighted.affinity.genre_fingerprint["Fighting"] == round(2 / (2 + 14 * 5), 4)
    fighting = next(a for a in weighted.affinity.anchors if a.tags == ("Fighting",))
    assert fighting.evidence_ids == ("play:10", "play:11")
    assert fighting.vector_app_ids == (10, 11)
    # The result carries the IDF it selected with, frozen, so reasons can name tags by it.
    assert dict(weighted.tag_idf) == IDF and dict(plain.tag_idf) == {}
    with pytest.raises(TypeError):
        weighted.tag_idf["Fighting"] = 1.0  # type: ignore[index]


async def test_generated_reasons_name_the_specific_shared_tag():
    from hyperion.recommender.run_adapter import generate_ranked_run_from_repository

    played = _sources()
    data = inputs(tuple(source(f) for f in played), membership=frozenset())
    rows = [feature(20, (GENERIC[0], "Fighting"), V1)]
    plain = await generate_ranked_run_from_repository(
        Repository(rows, played), 101, request(), data, expected_encoder_version=IDENTITY
    )
    specific = await generate_ranked_run_from_repository(
        Repository(rows, played),
        101,
        request(),
        data,
        expected_encoder_version=IDENTITY,
        tag_idf=IDF,
    )
    assert plain.items[0].app_id == specific.items[0].app_id == 20
    assert "Generic 00" in plain.items[0].shown_reason
    assert "Fighting" in specific.items[0].shown_reason


async def test_sql_retrieval_passes_the_catalog_idf_to_affinity(monkeypatch):
    from hyperion.catalog import encoder
    from hyperion.recommender import retrieval

    played = _sources()
    data = inputs(tuple(source(f) for f in played))
    repo = Repository([feature(20, ("Fighting",), V1)], played)
    sentinel = object()
    seen: list[object] = []

    async def fake_idf(session):
        seen.append(session)
        return dict(IDF)

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: IDENTITY)
    monkeypatch.setattr(retrieval, "SQLCandidateRepository", lambda *args: repo)
    monkeypatch.setattr(channels, "get_tag_idf", fake_idf)
    result = await channels.retrieve_candidates_detailed(sentinel, data, request())  # type: ignore[arg-type]
    assert seen == [sentinel]
    assert _interest(result)[0] == "Fighting"


@pytest.mark.parametrize("tag_idf", [None, {}])
async def test_missing_idf_keeps_the_raw_support_order(tag_idf):
    played = _sources()
    data = inputs(tuple(source(f) for f in played))
    result = await channels.retrieve_from_repository(
        Repository([feature(21, GENERIC, V2)], played),
        data,
        request(),
        expected_encoder_version=IDENTITY,
        tag_idf=tag_idf,
    )
    assert "Fighting" not in _interest(result)
