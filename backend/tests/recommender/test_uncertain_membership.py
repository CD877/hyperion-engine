"""Unresolved connected release evidence is neither ownership nor proof of absence."""

from dataclasses import replace
from uuid import uuid4

import pytest

from hyperion.catalog.playstation_registry import lookup_playstation_catalog
from hyperion.profile.connected import project_history
from hyperion.recommender.channels import RetrievalQuery, is_eligible, ownership
from tests.profile.test_connected import NOW, row
from tests.recommender.test_channels import Repository, feature, inputs, request

NAME = "UNCHARTED: Legacy of Thieves Collection"
APP = 1659420
IDENTITY = "playstation:uncharted-legacy-of-thieves-collection"


def history(*extra):
    return project_history(
        [row("mismatch", NAME, category="ps4_game"), *extra],
        [(APP, NAME)],
        playstation_ids={IDENTITY: APP},
    )


def test_exact_registry_platform_conflict_retains_external_evidence_and_uncertainty():
    result = history()
    entry = lookup_playstation_catalog(NAME)
    assert result.uncertain_app_ids == frozenset({APP})
    assert not result.app_ids
    assert result.native_games[0].tags == entry.tags
    assert result.native_games[0].metadata_source_urls == entry.source_urls
    unrelated = project_history(
        [row("other", "Uncharted")], [(APP, NAME)], playstation_ids={IDENTITY: APP}
    )
    assert not unrelated.uncertain_app_ids


@pytest.mark.parametrize("category", ["ps5_native_game", "pspc_game", None, "unknown"])
def test_confirmed_same_release_join_overrides_conflicting_platform_record(category):
    result = history(row("confirmed", NAME, category=category))
    assert result.app_ids == frozenset({APP})
    assert not result.uncertain_app_ids


def test_uncertainty_stays_on_reviewed_original_identity_and_never_marks_remake():
    original = "playstation:until-dawn-2015"
    result = project_history(
        [row("unknown", "Until Dawn", category="unknown")],
        [(-101, "Until Dawn"), (2172010, "Until Dawn")],
        playstation_ids={original: -101},
    )
    assert result.uncertain_app_ids == frozenset({-101})
    assert not result.games
    known = project_history(
        [row("original", "Until Dawn", category="ps4_game")],
        [(-101, "Until Dawn"), (2172010, "Until Dawn")],
        playstation_ids={original: -101},
    )
    assert known.app_ids == frozenset({-101}) and not known.uncertain_app_ids


@pytest.mark.parametrize(
    "scope,eligible", [("discovery", False), ("library", False), ("either", True)]
)
async def test_uncertain_candidate_scope_is_rechecked_after_untrusted_retrieval(scope, eligible):
    from hyperion.recommender.channels import retrieve_from_repository

    data = replace(inputs(membership=frozenset()), uncertain_app_ids=frozenset({APP}))
    assert ownership(APP, data) == "unknown"
    assert is_eligible(APP, data, request(scope=scope)) is eligible
    result = await retrieve_from_repository(
        Repository([feature(APP)]),
        data,
        request(scope=scope),
        expected_encoder_version=None,
    )
    assert (APP in {c.app_id for c in result.candidates}) is eligible
    assert all(c.ownership == "unknown" for c in result.candidates)


@pytest.mark.parametrize("provider", ["steam", "playstation"])
def test_positive_membership_overrides_uncertainty(provider):
    data = replace(
        inputs(membership=frozenset({APP}) if provider == "steam" else frozenset()),
        playstation_app_ids=frozenset({APP}) if provider == "playstation" else frozenset(),
        uncertain_app_ids=frozenset({APP}),
    )
    assert ownership(APP, data) == "owned"
    assert is_eligible(APP, data, request(scope="library"))
    assert not is_eligible(APP, data, request(scope="discovery"))


async def test_sql_and_frozen_discovery_remove_uncertainty_before_limit(db_session):
    from hyperion.catalog.store import catalog_feature_from_game
    from hyperion.evaluation.adapters import FrozenRepository
    from hyperion.recommender.retrieval import SQLCandidateRepository
    from tests.recommender.test_channels_sql import game

    rows = [game(APP, {"Action": 1}, NAME, reviews=10000), game(2, {"Action": 1}, reviews=100)]
    db_session.add_all(rows)
    await db_session.flush()
    data = replace(inputs(membership=frozenset()), uncertain_app_ids=frozenset({APP}))
    req = request(scope="discovery")
    query = RetrievalQuery("interest", "attributes", 1, tags=("Action",))
    sql = SQLCandidateRepository(db_session, data, req, None)
    frozen = FrozenRepository(
        tuple(catalog_feature_from_game(r) for r in rows),
        data,
        req,
        (),
        expected_encoder_version=None,
    )
    assert [f.app_id for f in await sql.fetch(query)] == [2]
    assert [f.app_id for f in await frozen.fetch(query)] == [2]
    owned = replace(data, current_owned_app_ids=frozenset({APP}))
    library = SQLCandidateRepository(db_session, owned, request(scope="library"), None)
    assert [f.app_id for f in await library.fetch(query)] == [APP]


async def test_real_loader_saved_either_and_discovery_keep_unresolved_membership_honest(
    db_factory, account_generations
):
    from hyperion.ingestion.store import reconcile_library
    from hyperion.models.psn import PsnConnection, PsnEvidence
    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.profile.service import get_profile_snapshot
    from hyperion.recommendation_runs.inputs import load_inputs, prepare_inputs
    from hyperion.recommendation_runs.repository import read_content
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run
    from tests.recommender.test_channels_sql import game

    generation = account_generations[101]
    async with db_factory.begin() as session:
        connection = PsnConnection(
            id=uuid4(), steam_id=101, auth_generation=generation, credentials=b"synthetic"
        )
        session.add(connection)
        published = game(APP, {"Action": 1}, NAME)
        published.playstation_catalog_id = IDENTITY
        session.add_all([published, game(2, {"Action": 1}, "Another adventure")])
        await session.flush()
        session.add(
            PsnEvidence(
                id=uuid4(),
                steam_id=101,
                auth_generation=generation,
                connection_id=connection.id,
                kind="game",
                source_key="mismatch",
                observed_at=NOW,
                data={"name": NAME, "category": "ps4_game", "playtime_seconds": 7200},
            )
        )
        await reconcile_library(session, 101, [], uuid4(), NOW, expected_auth_generation=generation)
        await session.flush()
        await get_profile_snapshot(session, 101, NOW, expected_auth_generation=generation)
        captured = await load_inputs(
            session, 101, request(as_of=NOW), expected_auth_generation=generation
        )
        assert captured.ranking.uncertain_app_ids == frozenset({APP})
        assert not captured.ranking.playstation_app_ids

    async def save(scope):
        return await create_or_reuse_run(
            db_factory,
            101,
            RunCreate(request_id=uuid4(), mode="playstyle", scope=scope),
            generate_ranked_run,
            NOW,
            expected_auth_generation=generation,
            input_loader=load_inputs,
            input_preparer=prepare_inputs,
        )

    either = await save("either")
    item = next(i for i in either.run.items if i.app_id == APP)
    assert item.pool == "unknown"
    assert item.ownership_label == "Library membership unknown"
    assert item.explanation["library_sources"] == []
    assert (
        "A matching title appears in connected history, but its platform "
        "or release could not be confirmed." in item.explanation["limitations"]
    )
    assert [i.app_id for i in either.run.unknown] == [APP]
    discovery = await save("discovery")
    assert {i.app_id for i in discovery.run.items} == {2}
    async with db_factory() as session:
        saved = await session.get(RecommendationRun, either.run.run_id)
        assert read_content(saved).run == either.run
