"""Actual Postgres/pgvector proofs; guarded D0 fixtures never skip setup failures."""

from dataclasses import replace

import pytest
from sqlalchemy import func, select

from hyperion.catalog import encoder
from hyperion.catalog.store import (
    catalog_feature_from_game,
    ensure_public_features,
    load_public_features,
)
from hyperion.decision.facets import ALL_FACETS, extract_facets
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.recommender import retrieval
from hyperion.recommender.channels import RetrievalQuery, retrieve_candidates_detailed
from tests.recommender.test_channels import IDENTITY, V1, inputs, request


def game(app, tags=None, name=None, reviews=100, vector=None):
    from hyperion.catalog.feature_contracts import make_encoder_input

    name = name or f"Synthetic {app}"
    tags = tags or {}
    digest = make_encoder_input(name, tags).input_hash
    return CatalogGame(
        app_id=app,
        name=name,
        tags=tags,
        positive=reviews,
        negative=0,
        embedding=vector,
        canonical_input_hash=digest,
        embedding_input_hash=digest if vector else None,
        embedding_encoder_version=IDENTITY if vector else None,
        metadata_status="ready",
    )


async def test_sql_scope_and_exclusions_are_applied_before_limit(db_session):
    db_session.add_all([game(i, {"JRPG": 1}, reviews=1000 - i) for i in range(1, 11)])
    await db_session.flush()
    data = replace(
        inputs(
            membership=frozenset({1, 2, 3, 4, 5}),
            states={
                6: UserGameState(6, status="completed"),
                7: UserGameState(7, excluded=True),
                8: UserGameState(8, enjoyment="not_for_me"),
            },
        ),
        active_dismissed_app_ids=frozenset({9}),
    )
    repo = retrieval.SQLCandidateRepository(db_session, data, request(scope="discovery"), None)
    rows = await repo.fetch(RetrievalQuery("interest", "attributes", 1, facets=("jrpg",)))
    assert [r.app_id for r in rows] == [10]
    repo2 = retrieval.SQLCandidateRepository(db_session, data, request(scope="library"), None)
    assert [r.app_id for r in await repo2.fetch(RetrievalQuery("backlog", "backlog", 2))] == [1, 2]
    unknown = retrieval.SQLCandidateRepository(
        db_session, inputs(), request(scope="discovery"), None
    )
    assert not await unknown.fetch(
        RetrievalQuery("explore", "explore", 1, sampling_seed="synthetic")
    )


async def test_sql_connected_history_matches_pure_scope_with_unknown_or_empty_steam(db_session):
    db_session.add_all([game(1, {"RPG": 1}), game(2, {"RPG": 1})])
    await db_session.flush()
    data = replace(inputs(), playstation_app_ids=frozenset({1}))
    repo = retrieval.SQLCandidateRepository(db_session, data, request(scope="library"), None)
    assert [f.app_id for f in await repo.fetch(RetrievalQuery("backlog", "backlog", 10))] == [1]
    repo = retrieval.SQLCandidateRepository(db_session, data, request(scope="discovery"), None)
    assert not await repo.fetch(RetrievalQuery("interest", "attributes", 10, tags=("RPG",)))
    repo = retrieval.SQLCandidateRepository(
        db_session,
        replace(data, current_owned_app_ids=frozenset()),
        request(scope="discovery"),
        None,
    )
    assert [
        f.app_id
        for f in await repo.fetch(RetrievalQuery("interest", "attributes", 10, tags=("RPG",)))
    ] == [2]


@pytest.mark.parametrize("facet", ALL_FACETS)
async def test_sql_facet_predicates_match_authoritative_extractor_including_names(
    db_session, facet
):
    samples = [
        ({}, "Mortal Kombat 1"),
        ({}, "Brawlhalla"),
        ({}, "King of Fighters XIII"),
        ({}, "Tekken 8"),
        ({}, "Naruto Ultimate Ninja Storm"),
        ({}, "Elden Ring"),
        ({"fighting": 1, "arcade": 1}, "Unknown"),
        ({"fighting": 1, "anime": 1}, "Unknown"),
        ({"2d fighter": 1}, "Unknown"),
        ({"Platform Fighter": 1}, "Unknown"),
        ({"Tag Fighter": 1}, "Unknown"),
        ({"3D Fighter": 1}, "Unknown"),
        ({"Arena Fighter": 1}, "Unknown"),
        ({"JRPG": 1}, "Unknown"),
        ({"Action-RPG": 1}, "Unknown"),
        ({"Tactical RPG": 1}, "Unknown"),
        ({"Turn-Based Tactics": 1, "RPG": 1}, "Unknown"),
        ({"Isometric": 1}, "Unknown"),
        ({"Souls": 1}, "Unknown"),
        ({"Open World": 1, "RPG": 1}, "Unknown"),
        ({"Party-Based RPG": 1}, "Unknown"),
        ({"4X": 1}, "Unknown"),
        ({"Grand Strategy": 1}, "Unknown"),
        ({"Management": 1}, "Unknown"),
        ({"Management": 1, "City Builder": 1}, "Unknown"),
        ({"Real-Time Strategy": 1}, "Unknown"),
        ({"Deckbuilder": 1, "Strategy": 1}, "Unknown"),
        ({"Action": 1}, "Unknown"),
        ({}, "Unknown"),
    ]
    db_session.add_all([game(i + 1, tags, name=name) for i, (tags, name) in enumerate(samples)])
    await db_session.flush()
    repo = retrieval.SQLCandidateRepository(db_session, inputs(), request(), None)
    result = await repo.fetch(RetrievalQuery("interest", "attributes", 100, facets=(facet,)))
    expected = {
        i + 1 for i, (tags, name) in enumerate(samples) if facet in extract_facets(tags, name)
    }
    assert {f.app_id for f in result} == expected


async def test_backlog_orders_interest_least_playtime_and_current_membership(db_session):
    db_session.add_all([game(1), game(2, {"JRPG": 1}), game(3), game(4)])
    db_session.add_all(
        [
            OwnedGame(steam_id=101, app_id=i, playtime_forever=minutes)
            for i, minutes in [(1, 5), (2, 1000), (3, 0), (4, 0)]
        ]
    )
    await db_session.flush()
    data = inputs(
        membership=frozenset({1, 2, 3}), preferences=PreferencesOut(facet_weights={"jrpg": 2.0})
    )
    repo = retrieval.SQLCandidateRepository(db_session, data, request(scope="library"), None)
    rows = await repo.fetch(RetrievalQuery("backlog", "backlog", 60, facets=("jrpg",)))
    assert [f.app_id for f in rows] == [2, 3, 1]
    assert all(f.embedding is None for f in rows)


async def test_actual_current_name_and_tags_verify_before_vector_admission(db_session, monkeypatch):
    valid = game(1, {"RPG": 1}, vector=V1)
    stale = game(2, {"RPG": 1}, vector=V1)
    stale.name = "Changed without recomputation"
    wrong = game(3, {"RPG": 1}, vector=V1)
    wrong.embedding_encoder_version = "different"
    db_session.add_all([valid, stale, wrong])
    await db_session.flush()
    from hyperion.profile.contracts import ProfileSourceContribution

    f = catalog_feature_from_game(valid)
    await ensure_public_features(db_session, [f])
    source = ProfileSourceContribution(1, 1.0, (("RPG", 1.0),), (), f.feature_hash)
    data = inputs((source,), membership=frozenset())
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: IDENTITY)
    result = await retrieve_candidates_detailed(db_session, data, request(scope="discovery"))
    assert any(c.app_id == 1 and c.embedding == V1 for c in result.candidates)
    assert all(not c.embedding for c in result.candidates if c.app_id in {2, 3})
    assert result.coverage["familiar"].rejected >= 1


async def test_public_features_deduplicate_readback_without_commit_or_catalog_mutation(
    db_session, monkeypatch
):
    db_session.add_all([game(i, {"JRPG": 1}) for i in range(1, 6)])
    await db_session.flush()
    before = [
        (r.app_id, r.name, r.tags, r.embedding_encoder_version, r.updated_at)
        for r in (await db_session.scalars(select(CatalogGame).order_by(CatalogGame.app_id))).all()
    ]

    async def forbidden_commit():
        raise AssertionError("retrieval must not commit")

    monkeypatch.setattr(db_session, "commit", forbidden_commit)
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: None)
    data = inputs(preferences=PreferencesOut(facet_weights={"jrpg": 2.0}))
    first = await retrieve_candidates_detailed(db_session, data, request())
    second = await retrieve_candidates_detailed(db_session, data, request())
    assert first.candidates == second.candidates
    assert await db_session.scalar(select(func.count()).select_from(CatalogFeature)) == 5
    loaded = await load_public_features(db_session, [c.feature_hash for c in first.candidates])
    assert set(loaded) == {c.feature_hash for c in first.candidates}
    after = [
        (r.app_id, r.name, r.tags, r.embedding_encoder_version, r.updated_at)
        for r in (await db_session.scalars(select(CatalogGame).order_by(CatalogGame.app_id))).all()
    ]
    assert before == after
    assert first.diagnostics.retrieval_queries <= 140 and first.diagnostics.inspected_rows <= 1200
    print(
        f"R2b synthetic SQL: queries={first.diagnostics.retrieval_queries}, "
        f"inspected={first.diagnostics.inspected_rows}, "
        f"elapsed_ms={first.diagnostics.elapsed_ms:.2f}"
    )


async def test_generation_failure_rolls_back_only_public_feature_writes(db_factory, monkeypatch):
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: None)
    async with db_factory() as session, session.begin():
        session.add_all([game(1), game(2), game(3)])
    with pytest.raises(RuntimeError, match="synthetic validation failed"):
        async with db_factory() as session, session.begin():
            result = await retrieve_candidates_detailed(session, inputs(), request())
            assert len(result.candidates) == 3
            assert await session.scalar(select(func.count()).select_from(CatalogFeature)) == 3
            raise RuntimeError("synthetic validation failed")
    async with db_factory() as session:
        assert await session.scalar(select(func.count()).select_from(CatalogFeature)) == 0
        assert await session.scalar(select(func.count()).select_from(CatalogGame)) == 3


async def test_representative_synthetic_catalog_measurement(db_session, monkeypatch):
    from sqlalchemy import insert

    from hyperion.catalog.feature_contracts import make_encoder_input
    from hyperion.profile.contracts import ProfileSourceContribution
    from tests.recommender.test_channels import V2

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: IDENTITY)
    tag_sets = [
        {"RPG": 1, "JRPG": 1, "Singleplayer": 1},
        {"Strategy": 1, "4X": 1, "Singleplayer": 1},
        {"Fighting": 1, "2D Fighter": 1, "Anime": 1},
        {"RTS": 1, "Strategy": 1, "Co-op": 1},
        {"Action RPG": 1, "RPG": 1, "Open World": 1},
        {"Turn-Based Tactics": 1, "RPG": 1},
        {"CRPG": 1, "Party-Based RPG": 1},
        {"Management": 1, "City Builder": 1},
    ]
    values = []
    for app in range(1, 2001):
        tags = tag_sets[(app - 1) % len(tag_sets)]
        name = f"Synthetic catalog {app}"
        digest = make_encoder_input(name, tags).input_hash
        values.append(
            dict(
                app_id=app,
                name=name,
                tags=tags,
                positive=100 + app % 300,
                negative=0,
                embedding=V1 if app % 2 else V2,
                canonical_input_hash=digest,
                embedding_input_hash=digest,
                embedding_encoder_version=IDENTITY,
                metadata_status="ready",
            )
        )
    await db_session.execute(insert(CatalogGame), values)
    source_rows = (
        await db_session.scalars(select(CatalogGame).where(CatalogGame.app_id <= 8))
    ).all()
    public = tuple(catalog_feature_from_game(row) for row in source_rows)
    await ensure_public_features(db_session, public)
    sources = tuple(
        ProfileSourceContribution(
            f.app_id,
            1.0,
            tuple((t, 1.0) for t, _ in f.tags),
            tuple((facet, 1.0) for facet in f.facets),
            f.feature_hash,
            1.0 if f.app_id == 2 else 0.0,
        )
        for f in public
    )
    data = inputs(
        sources,
        membership=frozenset(range(1, 9)),
        preferences=PreferencesOut(facet_weights={facet: 2.0 for facet in ALL_FACETS}),
    )
    results = []
    for _ in range(3):
        result = await retrieve_candidates_detailed(db_session, data, request())
        assert len(result.candidates) <= 300
        assert result.diagnostics.retrieval_queries <= 140
        assert result.diagnostics.inspected_rows <= 1200
        results.append(result)
    assert all(r.candidates == results[0].candidates for r in results)
    print(
        "R2b synthetic 2000-row catalog: "
        + "; ".join(
            f"{r.diagnostics.retrieval_queries} SELECTs, {r.diagnostics.inspected_rows} rows, "
            f"{len(r.candidates)} candidates, {r.diagnostics.elapsed_ms:.2f}ms"
            for r in results
        )
    )


async def test_load_apps_reads_named_rows_and_skips_withdrawn(db_session):
    withdrawn = game(3, {"JRPG": 1})
    withdrawn.metadata_status = "withdrawn"
    db_session.add_all([game(1, {"JRPG": 1}), game(2, {"Strategy": 1}), withdrawn])
    await db_session.flush()
    repo = retrieval.SQLCandidateRepository(db_session, inputs(), request(), None)
    loaded = await repo.load_apps([2, 1, 3, 99, 1])
    # A withdrawn or unknown id is absent, never an error; the rest carry their own feature.
    assert sorted(loaded) == [1, 2]
    assert loaded[1].name == "Synthetic 1" and loaded[1].tags == (("JRPG", 1),)
    assert await repo.load_apps([]) == {}
