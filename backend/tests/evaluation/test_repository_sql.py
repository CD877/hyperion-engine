from dataclasses import replace

from pydantic import TypeAdapter
from sqlalchemy import select
from tests.recommender.test_channels import IDENTITY, V1, inputs, request, source
from tests.recommender.test_channels_sql import game

from hyperion.catalog import encoder
from hyperion.catalog.store import catalog_feature_from_game, ensure_public_features
from hyperion.evaluation.adapters import FrozenRepository
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.recommender.channels import RetrievalQuery
from hyperion.recommender.contracts import GeneratedRun
from hyperion.recommender.retrieval import SQLCandidateRepository
from hyperion.recommender.run_adapter import (
    generate_ranked_run,
    generate_ranked_run_from_repository,
)
from hyperion.recommender.tag_idf import get_tag_idf


async def test_frozen_storage_matches_actual_sql_predicates_order_and_paging(
    db_session, monkeypatch
):
    games = [
        game(1, {"RPG": 1}, vector=(0.8, 0.6) + (0.0,) * 382),
        game(2, {"jrpg": 1}, vector=(10.0, 0.0) + (0.0,) * 382),
        game(3, {}, name="Tekken 8", vector=V1),
        game(4),
        game(5, {"RPG": 1}, reviews=1000, vector=V1),
        game(6, {"RPG": 1}, vector=V1),
        game(7, {"JRPG": 1}, vector=V1),
    ]
    games[5].name = "Changed input without rebuilt vector"
    db_session.add_all(games)
    db_session.add_all(
        [
            OwnedGame(steam_id=101, app_id=i, playtime_forever=t)
            for i, t in ((1, 30), (2, 5), (3, 10))
        ]
    )
    await db_session.flush()
    rows = (
        await db_session.scalars(
            select(CatalogGame)
            .order_by(CatalogGame.app_id)
            .execution_options(populate_existing=True)
        )
    ).all()
    features = tuple(catalog_feature_from_game(g) for g in rows)
    data = replace(
        inputs(
            (source(features[0]),),
            membership=frozenset({1, 2, 3}),
            preferences=PreferencesOut(facet_weights={"jrpg": 2}),
            states={5: UserGameState(5, excluded=True)},
        ),
        active_dismissed_app_ids=frozenset({7}),
    )
    await ensure_public_features(db_session, features[:1])
    queries = [
        RetrievalQuery("familiar", "vector", 3, vector=V1),
        RetrievalQuery("interest", "attributes", 2, tags=("rPg",)),
        RetrievalQuery("interest", "attributes", 4, facets=("3d_fighter",)),
        RetrievalQuery("backlog", "backlog", 3, facets=("jrpg",)),
        RetrievalQuery("explore", "explore", 3, omit_app_ids=frozenset({4}), sampling_seed="fixed"),
        RetrievalQuery("familiar", "vector", 1, offset=1, vector=V1),
        # Every kind omits rows the caller already holds, exactly as a later page does.
        RetrievalQuery("familiar", "vector", 3, vector=V1, omit_app_ids=frozenset({1, 2})),
        RetrievalQuery("interest", "attributes", 4, tags=("rPg",), omit_app_ids=frozenset({1})),
        RetrievalQuery("backlog", "backlog", 3, facets=("jrpg",), omit_app_ids=frozenset({2})),
    ]
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: IDENTITY)
    for membership in (frozenset({1, 2, 3}), frozenset(), None):
        current = replace(data, current_owned_app_ids=membership)
        for scope in ("library", "discovery", "either"):
            req = request(scope=scope)
            sql = SQLCandidateRepository(db_session, current, req, IDENTITY)
            memory = FrozenRepository(
                features,
                current,
                req,
                ((1, 30), (2, 5), (3, 10)),
                expected_encoder_version=IDENTITY,
            )
            for query in queries:
                expected = await sql.fetch(query)
                observed = await memory.fetch(query)
                assert observed == expected, (membership, scope, query.kind, query.offset)
    # One shared generator, exact scores/reasons/seed, measured clock diagnostics excluded.
    req = request(scope="either")
    left = await generate_ranked_run(db_session, 101, req, data)
    right = await generate_ranked_run_from_repository(
        FrozenRepository(
            features, data, req, ((1, 30), (2, 5), (3, 10)), expected_encoder_version=IDENTITY
        ),
        101,
        req,
        data,
        expected_encoder_version=IDENTITY,
        tag_idf=await get_tag_idf(db_session),
    )

    def stable(value):
        out = TypeAdapter(GeneratedRun).dump_python(value, mode="json")
        out["retrieval_metadata"]["diagnostics"].pop("elapsed_ms")
        for entry in out["retrieval_metadata"]["coverage"].values():
            entry.pop("elapsed_ms")
        return out

    assert stable(left) == stable(right)
