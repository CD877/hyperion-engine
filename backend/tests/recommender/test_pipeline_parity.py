"""One canonical policy, independent of surface limits; synthetic immutable evidence."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import TypeAdapter

from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input
from hyperion.evidence import EvidenceRef
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.affinity import project_affinity
from hyperion.profile.contracts import ProfileSnapshot, ProfileSourceContribution
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.contracts import (
    Candidate,
    GeneratedRun,
    PilotFlags,
    RankingInputs,
    RunContext,
    RunRequest,
)
from hyperion.recommender.pipeline import rank_candidates
from hyperion.recommender.run_adapter import build_generated_run, project_choices, project_items

NOW = datetime(2026, 10, 15, tzinfo=UTC)
V1 = (1.0, 0.0) + (0.0,) * 382
V2 = (0.0, 1.0) + (0.0,) * 382
ENCODER = "synthetic-reviewed"


def feature(app, tags=("RPG",), vector=None):
    encoded = make_encoder_input(str(app), tags)
    return CatalogFeatureData(
        app,
        str(app),
        tuple((t, 1) for t in tags),
        ("jrpg",) if "JRPG" in tags else (),
        100,
        0.8,
        10.0,
        vector,
        encoded.input_hash,
        encoded.input_hash if vector else None,
        ENCODER if vector else None,
        encoded,
    )


def data(
    features=(), *, states=None, weights=None, membership=None, dismissed=(), synced=NOW, revision=0
):
    sources = tuple(
        ProfileSourceContribution(
            f.app_id,
            1.0,
            tuple((t, 1.0) for t, _ in f.tags),
            tuple((t, 1.0) for t in f.facets),
            f.feature_hash,
            1.0 if f.app_id == 1 else 0.0,
        )
        for f in features
    )
    snapshot = ProfileSnapshot(
        UUID(int=2), "profile", PlayerProfile(101, NOW), "builder", 1, "catalog", sources
    )
    return RankingInputs(
        UUID(int=1),
        snapshot,
        PreferencesOut(revision=revision, facet_weights=weights or {}),
        states or {},
        "catalog",
        revision,
        0,
        0,
        frozenset(dismissed),
        "none",
        synced,
        None,
        membership,
    )


def req(**changes):
    return replace(RunRequest(UUID(int=3), "similar", RunContext(), NOW, scope="either"), **changes)


def cand(app, tags=("RPG",), vector=(), facets=(), channels=("familiar",)):
    return Candidate(
        app, str(app), vector, tags, facets, 100, 0.8, 10.0, "unknown", channels, str(app)
    )


def affinity(inputs, features):
    return project_affinity(
        inputs.profile_snapshot.source_contributions,
        {f.feature_hash: f for f in features},
        game_states=inputs.game_states,
        preferences=inputs.preferences,
        expected_encoder_version=ENCODER,
    )


def rank(candidates, inputs=None, request=None, features=()):
    inputs = inputs or data()
    return rank_candidates(
        tuple(candidates),
        inputs,
        request or req(),
        PilotFlags(),
        affinity=affinity(inputs, features),
    )


def eligible_ids(traces):
    return [t.app_id for t in traces if t.eligible]


def test_a_played_title_is_judged_against_the_rest_of_an_anchor_not_itself():
    unit = (0.6, 0.8) + (0.0,) * 382
    others = [feature(app, ("Fighting",), V1) for app in (2, 3)]
    played = feature(4, ("Fighting",), V2)
    inputs = data([*others, played])
    projection = affinity(inputs, [*others, played])
    traces = rank_candidates(
        (cand(4, ("Fighting",), V2), cand(5, ("Fighting",), V2), cand(6, ("Fighting",), unit)),
        inputs,
        req(),
        PilotFlags(),
        affinity=projection,
    )
    scores = {t.app_id: t.adjusted_score for t in traces}
    # Played title 4 and unplayed title 5 have the same vector. The other anchor members
    # sit at right angles to it, so title 4's own vector was its only similarity.
    assert scores[4] == pytest.approx(scores[5], abs=0.5)
    assert scores[4] < scores[6]


def test_a_title_alone_in_every_anchor_has_no_similarity_to_itself():
    played = feature(4, ("Fighting",), V2)
    inputs = data([played])
    trace = rank_candidates(
        (cand(4, ("Fighting",), V2),),
        inputs,
        req(),
        PilotFlags(),
        affinity=affinity(inputs, [played]),
    )[0]
    assert trace.adjusted_score < 0.5


def test_recent_centroid_leaves_the_candidate_out_too():
    recent = feature(1, ("RPG",), V2)  # data() gives only app 1 a recent weight
    other = feature(2, ("RPG",), V1)
    inputs = data([recent, other])
    projection = affinity(inputs, [recent, other])
    traces = rank_candidates(
        (cand(1, ("RPG",), V2), cand(3, ("RPG",), V2)),
        inputs,
        req(mode="mood"),
        PilotFlags(),
        affinity=projection,
    )
    scores = {t.app_id: t.adjusted_score for t in traces}
    # Unplayed title 3 resembles the recent centroid; title 1 is the recent centroid, so
    # without itself it falls back to lifetime anchors and earns nothing from itself.
    assert scores[3] > scores[1]


def test_psn_positive_membership_survives_unknown_steam_and_never_becomes_discovery():
    from hyperion.recommender.channels import ownership

    original = data()
    inputs = replace(original, playstation_app_ids=frozenset({10}))
    assert ownership(10, inputs) == "owned"
    assert ownership(11, inputs) == "unknown"
    assert eligible_ids(rank([cand(10), cand(11)], inputs, req(scope="library"))) == [10]
    known_empty = replace(inputs, current_owned_app_ids=frozenset())
    assert eligible_ids(rank([cand(10), cand(11)], known_empty, req(scope="discovery"))) == [11]
    generated = build_generated_run(
        rank([cand(10)], inputs), inputs, req(), notes=(), sampling_seed="s"
    )
    assert generated.items[0].explanation["library_sources"] == ("playstation",)


def test_forced_refresh_prioritizes_supported_alternatives_but_keeps_stable_normal_ranking():
    features = (feature(1),)
    inputs = replace(data(features), previous_suggested_app_ids=frozenset({10, 11, 12}))
    candidates = [cand(i) for i in range(10, 16)] + [cand(20, tags=("Unrelated",))]
    ordinary = rank(candidates, inputs, req(), features)
    refreshed = rank(candidates, inputs, req(force_refresh=True), features)
    assert eligible_ids(ordinary)[:3] == [10, 11, 12]
    assert eligible_ids(refreshed)[:3] == [13, 14, 15]
    assert eligible_ids(refreshed).index(20) > eligible_ids(refreshed).index(10)
    assert refreshed == rank(candidates, inputs, req(force_refresh=True), features)
    exhausted = rank(candidates[:2], inputs, req(force_refresh=True), features)
    run = build_generated_run(
        exhausted, inputs, req(force_refresh=True), notes=(), sampling_seed="s"
    )
    assert "refresh_limited_alternatives" in run.notes


def test_correction_removes_mixed_anchor_support_without_mutating_observations():
    sources = (feature(1, ("JRPG",), V1), feature(2, ("RTS",), V2))
    original = data(sources)
    changed = replace(original, game_states={1: UserGameState(1, enjoyment="not_for_me")})
    candidates = (cand(10, ("JRPG",), V1), cand(11, ("RTS",), V2))
    assert eligible_ids(rank(candidates, original, features=sources))[0] == 10
    traces = rank(candidates, changed, features=sources)
    assert eligible_ids(traces)[0] == 11
    assert all(
        1 not in e.app_ids for t in traces for e in t.evidence_refs if e.source == "observed_play"
    )
    assert changed.profile_snapshot == original.profile_snapshot


@pytest.mark.parametrize("status", ["completed", "played_elsewhere", "paused", "dropped"])
def test_non_dislike_states_keep_positive_support(status):
    sources = (feature(1, ("JRPG",), V1),)
    inputs = data(sources, states={1: UserGameState(1, status=status)})
    assert rank([cand(10, vector=V1)], inputs, features=sources)[0].features["anchor_cosine"] == 1


def test_modes_use_supported_components_and_recent_freshness():
    sources = (feature(1, ("JRPG",), V1), feature(2, ("RTS",), V2))
    inputs = data(sources)
    candidates = (cand(10, ("Other",), V1), cand(11, ("JRPG", "RTS"), (0.6, 0.8) + (0.0,) * 382))
    assert eligible_ids(rank(candidates, inputs, req(mode="similar"), sources))[0] == 10
    assert eligible_ids(rank(candidates, inputs, req(mode="playstyle"), sources))[0] == 11
    assert eligible_ids(rank(candidates, inputs, req(mode="mood"), sources))[0] == 10
    stale = replace(inputs, library_synced_at=NOW - timedelta(days=2))
    traces = rank(candidates, stale, req(mode="mood"), sources)
    assert all(t.features["recent_cosine"] is None for t in traces)


def test_preferences_apply_to_every_channel_before_diversity_and_direct_state_wins():
    sources = (feature(1, ("JRPG",), V1),)
    candidates = tuple(
        cand(i, ("JRPG",), V1, ("jrpg",) if i == 10 else (), (channel,))
        for i, channel in zip(
            range(10, 16),
            ("familiar", "recent", "interest", "explore", "compatible", "backlog"),
            strict=True,
        )
    )
    inputs = data(sources, weights={"jrpg": 0.25}, revision=1)
    traces = rank(candidates, inputs, features=sources)
    assert eligible_ids(traces).index(10) > 0
    assert next(t for t in traces if t.app_id == 10).adjusted_score == 0.25
    changed = replace(
        inputs, preferences=PreferencesOut(revision=2, facet_weights={"jrpg": 4}), prefs_revision=2
    )
    assert eligible_ids(rank(candidates, changed, features=sources))[0] == 10
    blocked = replace(changed, game_states={10: UserGameState(10, status="completed")})
    assert 10 not in eligible_ids(rank(candidates, blocked, features=sources))


@pytest.mark.parametrize(
    "scope,membership,expected",
    [
        ("library", frozenset({10}), [10]),
        ("discovery", frozenset({10}), [11]),
        ("library", None, []),
        ("discovery", None, []),
        ("either", None, [10, 11]),
    ],
)
def test_scope_uses_current_membership_over_candidate_labels(scope, membership, expected):
    assert (
        eligible_ids(rank([cand(10), cand(11)], data(membership=membership), req(scope=scope)))
        == expected
    )


def test_all_excluded_equal_scores_missing_vectors_and_order_are_safe():
    candidates = [cand(12), cand(10), cand(11, vector=V1)]
    assert eligible_ids(rank(candidates)) == [10, 11, 12]
    assert rank([]) == ()
    blocked = data(states={i: UserGameState(i, status="completed") for i in (10, 11, 12)})
    assert eligible_ids(rank(candidates, blocked)) == []
    assert rank([cand(10)])[0].base_score == 0
    assert rank(candidates) == rank(reversed(candidates))


def test_canonical_bounds_and_surface_projection_preserve_all_evidence():
    inputs = data(membership=frozenset(range(1, 21)))
    traces = rank([cand(i) for i in range(1, 61)], inputs)
    generated = build_generated_run(traces, inputs, req(), notes=(), sampling_seed="seed")
    before = TypeAdapter(GeneratedRun).dump_json(generated)
    assert len(generated.items) == 24
    assert len(generated.owned_app_ids) <= 12 and len(generated.discovery_app_ids) <= 12
    small, large = project_items(generated, limit=5), project_items(generated, limit=20)
    assert small == large[:5]
    choices = project_choices(generated, dismissed_app_ids=frozenset({generated.lead_app_id}))
    assert choices[0] != generated.lead_app_id and set(choices[1]) <= {
        i.app_id for i in generated.items
    }
    assert TypeAdapter(GeneratedRun).dump_json(generated) == before
    assert len(generated.candidate_snapshot) == 60


def test_context_preserves_unknown_duration_energy_and_verified_social_conflict():
    evidence = EvidenceRef(
        "capability:10",
        "catalog_capability",
        "catalog",
        (10,),
        None,
        1,
        None,
        "supported",
        {"verified": True, "capability": "multiplayer_only"},
    )
    candidate = replace(cand(10), evidence=(evidence,))
    inputs = data()
    request = req(context=RunContext(available_minutes=30, energy="low", social="solo"))
    generated = build_generated_run(
        rank([candidate, cand(11, ("Multiplayer",))], inputs, request),
        inputs,
        request,
        notes=(),
        sampling_seed="seed",
    )
    by_id = {i.app_id: {a.field: a.status for a in i.context_assessments} for i in generated.items}
    assert by_id[10] == {
        "available_minutes": "not_assessed",
        "energy": "not_assessed",
        "social": "conflict",
        "discovery": "assessed",
    }
    assert by_id[11]["social"] == "not_assessed"


def test_four_positional_parameters_never_reuse_stale_snapshot_vectors():
    sources = (feature(1, ("RPG",), V1),)
    inputs = data(sources)
    assert (
        rank_candidates((cand(10, vector=V1),), inputs, req(), PilotFlags())[0].features[
            "anchor_cosine"
        ]
        is None
    )


def test_pilots_fail_closed_and_duplicate_ids_rejected():
    with pytest.raises(ValueError, match="pilot"):
        rank_candidates((cand(10),), data(), req(), PilotFlags(series_intelligence=True))
    with pytest.raises(ValueError, match="unique"):
        rank([cand(10), cand(10)])


def test_omitted_affinity_does_not_reuse_candidate_observed_citations():
    sources = (feature(1, ("RPG",), V1),)
    inputs = data(sources)
    stale_ref = affinity(inputs, sources).evidence[0]
    candidate = replace(cand(10, vector=V1), evidence=(stale_ref,))
    trace = rank_candidates((candidate,), inputs, req(), PilotFlags())[0]
    assert all(e.source != "observed_play" for e in trace.evidence_refs)


def test_diversity_actually_penalizes_duplicate_vectors_and_preserves_missing():
    sources = (feature(1, ("RPG",), V1), feature(2, ("RTS",), V2))
    inputs = data(sources)
    traces = rank(
        [cand(10, vector=V1), cand(11, vector=V1), cand(12, vector=V2), cand(13)],
        inputs,
        features=sources,
    )
    assert eligible_ids(traces) == [10, 12, 11, 13]
    assert traces[1].features["diversity_penalty"] == 0
    assert traces[2].features["diversity_penalty"] == 1
    assert traces[3].features["diversity_penalty"] == 0


def test_feedback_revision_is_audit_only_and_active_dismissal_expiry_readmits():
    candidates = (cand(10, facets=("jrpg",)), cand(11))
    inputs = data(weights={"jrpg": 2})
    original = rank(candidates, inputs)
    assert rank(candidates, replace(inputs, feedback_revision=99)) == original
    blocked = replace(
        inputs, active_dismissed_app_ids=frozenset({10}), active_dismissal_digest="active"
    )
    assert eligible_ids(rank(candidates, blocked)) == [11]
    assert (
        rank(
            candidates,
            replace(
                blocked, active_dismissed_app_ids=frozenset(), active_dismissal_digest="expired"
            ),
        )
        == original
    )
    permanent = replace(inputs, game_states={10: UserGameState(10, excluded=True)})
    assert eligible_ids(rank(candidates, permanent)) == [11]


@pytest.fixture
async def real_canonical_capture(db_factory, account_generations):
    """Trusted fixture injection only: no production loader, provider or live DB."""
    from uuid import uuid4

    from hyperion.models.catalog_game import CatalogGame
    from hyperion.models.profile_snapshot import ProfileSnapshotRow
    from hyperion.recommendation_runs.service import CapturedInputs
    from hyperion.recommender.version import EVIDENCE_POLICY_VERSION

    inputs = replace(
        data(membership=frozenset({10}), weights={"jrpg": 2}),
        auth_generation=account_generations[101],
    )
    snapshot = replace(inputs.profile_snapshot, snapshot_id=uuid4())
    inputs = replace(inputs, profile_snapshot=snapshot)
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=10, name="Synthetic JRPG", tags={"JRPG": 1}, positive=100, negative=0
            )
        )
        session.add(
            ProfileSnapshotRow(
                id=snapshot.snapshot_id,
                steam_id=101,
                auth_generation=inputs.auth_generation,
                profile_version=snapshot.profile_version,
                builder_version=snapshot.builder_version,
                ingestion_revision=1,
                catalog_version="catalog",
                as_of=NOW,
                profile=TypeAdapter(PlayerProfile).dump_python(snapshot.profile, mode="json"),
                provenance={},
            )
        )

    async def loader(session, steam_id, request, *, expected_auth_generation):
        assert expected_auth_generation == inputs.auth_generation
        assert steam_id == 101
        return CapturedInputs(inputs, EVIDENCE_POLICY_VERSION)

    return inputs, loader


async def sql_count(factory, model):
    from sqlalchemy import func, select

    async with factory() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def save_real(factory, inputs, loader, generator=None):
    from uuid import uuid4

    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    return await create_or_reuse_run(
        factory,
        101,
        RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
        generator or generate_ranked_run,
        NOW,
        expected_auth_generation=inputs.auth_generation,
        input_loader=loader,
    )


async def test_real_retrieval_generator_public_commit_retained_feature_and_private_fk(
    db_factory, real_canonical_capture
):
    from sqlalchemy import select, update

    from hyperion.catalog import encoder
    from hyperion.entitlements.quota import count_successful_forced_runs
    from hyperion.models.catalog_feature import CatalogFeature
    from hyperion.models.catalog_game import CatalogGame
    from hyperion.models.recommendation_run import RecommendationCandidateFeature, RecommendationRun
    from hyperion.recommendation_runs.repository import read_content
    from hyperion.recommendation_runs.service import get_run

    inputs, loader = real_canonical_capture
    assert await sql_count(db_factory, CatalogFeature) == 0
    result = await save_real(db_factory, inputs, loader)
    assert result.created and result.run.lead.app_id == 10
    assert await sql_count(db_factory, CatalogFeature) == 1
    assert await sql_count(db_factory, RecommendationCandidateFeature) == 1
    async with db_factory.begin() as session:
        row = await session.scalar(select(RecommendationRun))
        stored = read_content(row)
        trace = stored.generated.candidate_snapshot[0]
        feature = await session.get(CatalogFeature, trace.feature_hash)
        assert (
            feature.app_id == 10 and stored.generation_key.auth_generation == inputs.auth_generation
        )
        from hyperion.recommender.version import EVIDENCE_POLICY_VERSION

        assert (
            stored.generated.sampling_seed
            and stored.generated.policy_version == EVIDENCE_POLICY_VERSION
        )
        assert stored.generated.retrieval_metadata["diagnostics"]["retrieval_queries"] > 0
        assert "retrieval_metadata" not in result.run.model_dump()
        assert await count_successful_forced_runs(session, 101, NOW.date()) == 1
        await session.execute(
            update(CatalogGame)
            .where(CatalogGame.app_id == 10)
            .values(name="Changed mutable name", tags={"RTS": 1})
        )
    async with db_factory() as session:
        assert (
            await get_run(
                session, 101, result.run.run_id, expected_auth_generation=inputs.auth_generation
            )
            == result.run
        )
    assert "score" not in result.run.items[0].model_dump()
    # Offline fallback is allowed regardless of local encoder availability.
    assert encoder.verified_encoder_version() is None or isinstance(
        encoder.verified_encoder_version(), str
    )


async def test_real_generator_failure_rolls_back_new_public_features_and_no_charge(
    db_factory, real_canonical_capture
):
    from hyperion.models.catalog_feature import CatalogFeature
    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.recommender.run_adapter import generate_ranked_run

    inputs, loader = real_canonical_capture

    async def fail_after_real_retrieval(session, steam_id, request, captured):
        generated = await generate_ranked_run(session, steam_id, request, captured)
        assert generated.items
        raise RuntimeError("synthetic failure after public ensure")

    with pytest.raises(RuntimeError, match="synthetic failure"):
        await save_real(db_factory, inputs, loader, fail_after_real_retrieval)
    assert await sql_count(db_factory, CatalogFeature) == 0
    assert await sql_count(db_factory, RecommendationRun) == 0


async def test_real_generator_erasure_recreation_preserves_fence_and_rejects_old_redis_session(
    db_factory, real_canonical_capture, fake_redis, monkeypatch
):
    import asyncio

    from fastapi import HTTPException
    from sqlalchemy import delete

    from hyperion.auth import session as auth_session
    from hyperion.auth.models import User
    from hyperion.models.recommendation_event import RecommendationEvent
    from hyperion.models.recommendation_run import (
        RecommendationImpression,
        RecommendationRequest,
        RecommendationRun,
    )
    from hyperion.recommendation_runs.service import get_current_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    inputs, loader = real_canonical_capture
    monkeypatch.setattr(auth_session, "get_sessionmaker", lambda: db_factory)
    cookie = await auth_session.create_session(101, auth_generation=inputs.auth_generation)
    entered, release = asyncio.Event(), asyncio.Event()

    async def paused(session, steam_id, request, captured):
        assert captured.auth_generation == inputs.auth_generation
        generated = await generate_ranked_run(session, steam_id, request, captured)
        entered.set()
        await release.wait()
        return generated

    task = asyncio.create_task(save_real(db_factory, inputs, loader, paused))
    try:
        await asyncio.wait_for(entered.wait(), 10)
        async with db_factory.begin() as session:
            await session.execute(delete(User).where(User.steam_id == 101))
            replacement = User(steam_id=101)
            session.add(replacement)
            await session.flush()
            replacement_generation = replacement.auth_generation
        assert replacement_generation != inputs.auth_generation

        async def failed_cleanup(*args, **kwargs):
            raise RuntimeError("synthetic Redis cleanup outage")

        monkeypatch.setattr(fake_redis, "delete", failed_cleanup)
        with pytest.raises(RuntimeError, match="cleanup outage"):
            await auth_session.destroy_session(cookie["value"])
        assert await fake_redis.exists(f"session:{cookie['value']}")
        assert await auth_session.refresh_session(cookie["value"]) is None
        release.set()
        with pytest.raises(HTTPException) as stale:
            await asyncio.wait_for(task, 10)
        assert stale.value.status_code == 401
        for model in (
            RecommendationRun,
            RecommendationRequest,
            RecommendationImpression,
            RecommendationEvent,
        ):
            assert await sql_count(db_factory, model) == 0
        async with db_factory() as session:
            assert (
                await get_current_run(session, 101, expected_auth_generation=replacement_generation)
                is None
            )
    finally:
        release.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def test_direct_ineligibility_precedes_scores_and_preference_adjustments():
    sources = (feature(1, ("JRPG",), V1),)
    inputs = data(sources, states={10: UserGameState(10, excluded=True)}, weights={"jrpg": 4})
    trace = rank([cand(10, ("JRPG",), V1, ("jrpg",))], inputs, features=sources)[0]
    assert not trace.eligible
    assert trace.base_score == trace.adjusted_score == trace.selection_score == 0
    assert trace.adjustments == ()


def test_generated_reasons_use_same_corrected_affinity_as_ranking():
    sources = (feature(1, ("JRPG",), V1), feature(2, ("RTS",), V2))
    inputs = data(sources, states={1: UserGameState(1, enjoyment="not_for_me")})
    traces = rank([cand(10, ("RTS",), V2)], inputs, features=sources)
    generated = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="seed", candidates=(cand(10, ("RTS",), V2),)
    )
    facts = generated.items[0].explanation["facts"]
    observed = [f for f in facts if f["kind"] == "played_tag_overlap"]
    assert len(observed) == 1 and observed[0]["app_ids"] == (2,)
    assert generated.items[0].shown_reason.startswith("Shares RTS catalog")


@pytest.mark.parametrize("mode", ["similar", "playstyle", "mood"])
def test_central_eligible_union_is_mode_independent(mode):
    inputs = data(states={10: UserGameState(10, excluded=True)}, dismissed={11})
    traces = rank([cand(10), cand(11), cand(12)], inputs, req(mode=mode))
    assert eligible_ids(traces) == [12]


@pytest.mark.parametrize("empty", [False, True])
async def test_generator_retains_exact_internal_retrieval_coverage_without_public_diagnostics(
    monkeypatch,
    empty,
):
    from hyperion.recommender import run_adapter
    from hyperion.recommender.channels import ChannelCoverage, RetrievalDiagnostics, RetrievalResult

    inputs = data()
    projected = affinity(inputs, ())
    detailed = RetrievalResult(
        () if empty else (cand(10),),
        ("limited",),
        {"familiar": 100},
        {
            "familiar": ChannelCoverage(
                100, returned=1, inspected=2, rejected=1, query_count=1, elapsed_ms=1.25
            )
        },
        RetrievalDiagnostics(1, 2, 1, 1.25, 1),
        "exact-seed",
        (),
        projected,
    )

    async def retrieve(session, captured, request):
        assert captured is inputs
        return detailed

    monkeypatch.setattr(run_adapter, "retrieve_candidates_detailed", retrieve)
    generated = await run_adapter.generate_ranked_run(None, 101, req(), inputs)
    assert generated.retrieval_metadata["effective_quotas"]["familiar"] == 100
    assert generated.retrieval_metadata["coverage"]["familiar"]["returned"] == 1
    assert generated.retrieval_metadata["diagnostics"]["elapsed_ms"] == 1.25
    with pytest.raises(TypeError):
        generated.retrieval_metadata["coverage"]["familiar"]["returned"] = 99
    assert generated.sampling_seed == "exact-seed"
    assert all(
        f["kind"] != "retrieval_coverage"
        for item in generated.items
        for f in item.explanation["facts"]
    )


def test_old_generated_payload_hydrates_default_empty_retrieval_metadata():
    import json

    generated = build_generated_run(rank([cand(10)]), data(), req(), notes=(), sampling_seed="seed")
    adapter = TypeAdapter(GeneratedRun)
    old = adapter.dump_python(generated, mode="json")
    old.pop("retrieval_metadata")
    hydrated = adapter.validate_json(json.dumps(old))
    assert hydrated.retrieval_metadata == {}
    assert (
        hydrated.items == generated.items
        and hydrated.candidate_snapshot == generated.candidate_snapshot
    )


def test_many_sources_retain_bounded_candidate_relevant_citations_and_exact_rank_features():
    sources = tuple(feature(i, ("RPG", "JRPG"), V1) for i in range(1, 122))
    inputs = data(sources, weights={"jrpg": 1.2})
    traces = rank(
        [cand(i, ("RPG", "JRPG"), V1, ("jrpg",)) for i in range(200, 500)], inputs, features=sources
    )
    assert len(traces) == 300
    hashes = {s.app_id: s.feature_hash for s in inputs.profile_snapshot.source_contributions}
    for trace in traces:
        assert trace.features["anchor_cosine"] == 1
        assert trace.base_score == 1 and trace.adjusted_score == 1.2
        assert len(trace.evidence_refs) <= 4
        observed = [e for e in trace.evidence_refs if e.source == "observed_play"]
        assert len(observed) == 1 and observed[0].sample_size == 121
        assert len(observed[0].app_ids) <= 10
        assert observed[0].detail["basis"] == "aggregate_anchor_support"
        for cited in observed[0].detail["source_features"]:
            assert hashes[cited["app_id"]] == cited["feature_hash"]
        assert "tags" not in observed[0].detail
    generated = build_generated_run(traces, inputs, req(), notes=(), sampling_seed="seed")
    assert len(TypeAdapter(GeneratedRun).dump_json(generated)) < 1024 * 1024
    assert all(len(item.explanation["facts"]) <= 2 for item in generated.items)
    assert all(
        e.source != "observed_play" or e.kind == "observed_affinity"
        for t in traces
        for e in t.evidence_refs
    )


@pytest.mark.parametrize("mode", ["similar", "playstyle", "mood"])
def test_vector_citations_exclude_unrelated_vectorless_observations_before_example_bound(mode):
    sources = tuple(feature(i, (f"Unrelated{i}",)) for i in range(1, 13)) + (
        feature(20, ("VectorSupport",), V1),
    )
    inputs = data(sources)
    traces = rank([cand(100, ("CandidateOnly",), V1)], inputs, req(mode=mode), sources)
    trace = traces[0]
    # Recent is unavailable because the sole recent observation has no vector.
    observed = next(e for e in trace.evidence_refs if e.source == "observed_play")
    assert trace.features["anchor_cosine"] == 1 and trace.features["overlap"] == 0
    assert observed.app_ids == (20,)
    assert observed.sample_size == trace.features["supporting_source_count"] == 1
    assert observed.detail["basis"] == "aggregate_anchor_support"
    assert observed.detail["source_features"][0]["feature_hash"] == sources[-1].feature_hash


def test_selected_vector_and_genuine_overlap_sources_both_retain_provenance():
    sources = (
        feature(1, ("VectorOnly",), V1),
        feature(2, ("CandidateTag",)),
        feature(3, ("Unrelated",)),
    )
    inputs = data(sources)
    trace = rank([cand(100, ("CandidateTag",), V1)], inputs, features=sources)[0]
    observed = next(e for e in trace.evidence_refs if e.source == "observed_play")
    assert set(observed.app_ids) == {1, 2}
    assert observed.sample_size == 2
    assert trace.features["anchor_cosine"] == 1 and trace.features["overlap"] > 0


def test_mood_recent_zero_does_not_emit_unused_lifetime_support_or_reason():
    sources = (feature(1, ("RecentOnly",), V1), feature(2, ("LifetimeOnly",), V2))
    inputs = data(sources)
    request = req(mode="mood")
    traces = rank([cand(100, ("CandidateOnly",), V2)], inputs, request, sources)
    trace = traces[0]
    assert trace.features["anchor_cosine"] == 1 and trace.features["recent_cosine"] == 0
    assert trace.features["overlap"] == trace.base_score == trace.adjusted_score == 0
    assert not any(e.source == "observed_play" for e in trace.evidence_refs)
    assert trace.features["supporting_source_count"] == 0
    generated = build_generated_run(traces, inputs, request, notes=(), sampling_seed="unchanged")
    assert generated.items[0].shown_reason == "An exploratory pick; evidence is limited."
    assert generated.items[0].explanation["strength"] == "unknown"


def test_mood_unavailable_recent_still_cites_selected_lifetime_fallback():
    sources = (feature(1, ("VectorlessRecent",)), feature(2, ("LifetimeOnly",), V2))
    inputs = data(sources)
    request = req(mode="mood")
    traces = rank([cand(100, ("CandidateOnly",), V2)], inputs, request, sources)
    trace = traces[0]
    assert trace.features["recent_cosine"] is None and trace.base_score == 1
    observed = next(e for e in trace.evidence_refs if e.source == "observed_play")
    assert observed.app_ids == (2,) and observed.sample_size == 1
    generated = build_generated_run(
        traces,
        inputs,
        request,
        notes=(),
        sampling_seed="unchanged",
        candidates=(cand(100, ("CandidateOnly",), V2),),
    )
    assert generated.items[0].shown_reason == (
        "Catalog similarity to an aggregate of retained positive-play evidence; "
        "evidence is limited."
    )


def test_mood_selected_positive_recent_aggregate_ignores_unused_lifetime_members():
    sources = (
        feature(1, ("RecentOnly",), V1),
        feature(2, ("LifetimeOnly",), V2),
        feature(3, ("Unrelated",)),
    )
    inputs = data(sources)
    trace = rank(
        [cand(100, ("CandidateOnly",), (0.6, 0.8) + (0.0,) * 382)],
        inputs,
        req(mode="mood"),
        sources,
    )[0]
    assert trace.features["anchor_cosine"] > trace.features["recent_cosine"] > 0
    observed = next(e for e in trace.evidence_refs if e.source == "observed_play")
    assert observed.app_ids == (1,) and observed.sample_size == 1


def test_mood_recent_zero_can_explain_genuine_overlap_without_lifetime_similarity_claim():
    sources = (feature(1, ("RecentOnly",), V1), feature(2, ("Shared",), V2))
    inputs = data(sources)
    request = req(mode="mood")
    traces = rank([cand(100, ("Shared",), V2)], inputs, request, sources)
    observed = next(e for e in traces[0].evidence_refs if e.source == "observed_play")
    assert observed.app_ids == (2,)
    assert observed.detail["basis"] == "tag_facet_overlap"
    generated = build_generated_run(
        traces,
        inputs,
        request,
        notes=(),
        sampling_seed="unchanged",
        candidates=(cand(100, ("Shared",), V2),),
    )
    assert generated.items[0].shown_reason.startswith("Shares Shared catalog")


@pytest.mark.parametrize("vectors", [False, True])
def test_old_contributor_metadata_fails_closed_without_changing_score_order_or_seed(vectors):
    from hyperion.recommender.channels import sampling_seed

    sources = (feature(1, ("SourceTag",), V1 if vectors else None), feature(2, ("Other",)))
    inputs = data(sources)
    projection = affinity(inputs, sources)
    legacy = replace(
        projection, anchors=tuple(replace(a, vector_app_ids=()) for a in projection.anchors)
    )
    candidates = (
        cand(100, ("CandidateOnly",), V1),
        cand(101, ("Other",)),
        cand(102, ("SourceTag",)),
    )
    request = req()
    current = rank_candidates(candidates, inputs, request, PilotFlags(), affinity=projection)
    restored = rank_candidates(candidates, inputs, request, PilotFlags(), affinity=legacy)
    components = (
        "anchor_cosine",
        "recent_cosine",
        "tag_overlap",
        "facet_overlap",
        "overlap",
        "preference_multiplier",
        "series_multiplier",
        "relevance",
        "diversity_penalty",
    )
    for before, after in zip(current, restored, strict=True):
        assert (
            before.app_id,
            before.base_score,
            before.adjusted_score,
            before.selection_score,
            before.adjustments,
        ) == (
            after.app_id,
            after.base_score,
            after.adjusted_score,
            after.selection_score,
            after.adjustments,
        )
        assert {k: before.features[k] for k in components} == {
            k: after.features[k] for k in components
        }
    seed = sampling_seed(inputs, request)
    assert seed == sampling_seed(inputs, request)
    if vectors:
        candidate = next(t for t in restored if t.app_id == 100)
        assert not any(e.source == "observed_play" for e in candidate.evidence_refs)
    else:
        assert current == restored
        assert build_generated_run(
            current, inputs, request, notes=(), sampling_seed=seed
        ) == build_generated_run(restored, inputs, request, notes=(), sampling_seed=seed)


def test_diversity_never_promotes_low_relevance_candidates_above_relevant_ones():
    sources = (feature(1, ("RPG",), V1),)
    inputs = data(sources)
    near = (0.9, 0.436) + (0.0,) * 382
    weak = (0.2, 0.98) + (0.0,) * 382
    candidates = [
        cand(10, vector=V1),
        cand(11, vector=V1),
        cand(12, vector=near),
        cand(20, vector=weak),
    ]
    traces = rank(candidates, inputs, req(mode="similar"), sources)
    # Rank-position relevance let the dissimilar weak match jump ahead for diversity.
    assert eligible_ids(traces) == [10, 11, 12, 20]
    by_id = {t.app_id: t for t in traces}
    assert by_id[10].features["relevance"] == 1.0
    assert by_id[20].features["relevance"] < 0.6


def test_multiplayer_only_titles_are_down_weighted_for_single_player_history():
    solo_history = (
        feature(1, ("RPG", "Singleplayer"), V1),
        feature(2, ("RPG", "Singleplayer"), V1),
    )
    solo = cand(10, ("RPG", "Singleplayer"), V1)
    online = cand(11, ("RPG", "Multiplayer", "Online PvP"), V1)
    traces = rank([solo, online], data(solo_history), req(mode="playstyle"), solo_history)
    by_id = {t.app_id: t for t in traces}
    assert by_id[10].features["mode_fit"] == 1.0
    assert by_id[11].features["mode_fit"] == pytest.approx(0.35)
    assert eligible_ids(traces)[0] == 10
    # A history that includes multiplayer-only play keeps those titles at full weight.
    mixed = (feature(1, ("RPG", "Singleplayer"), V1), feature(2, ("RPG", "Multiplayer"), V1))
    traces = rank([solo, online], data(mixed), req(mode="playstyle"), mixed)
    assert {t.app_id: t for t in traces}[11].features["mode_fit"] == 1.0


def test_xbox_history_is_owned_membership_with_its_own_label():
    from hyperion.private_api_contract import issued_ownership_label
    from hyperion.recommender.channels import ownership

    inputs = replace(data(), xbox_app_ids=frozenset({10}), playstation_app_ids=frozenset({11}))
    assert ownership(10, inputs) == "owned"
    generated = build_generated_run(
        rank([cand(10), cand(11)], inputs), inputs, req(), notes=(), sampling_seed="s"
    )
    sources = {i.app_id: i.explanation["library_sources"] for i in generated.items}
    assert sources[10] == ("xbox",) and sources[11] == ("playstation",)
    assert issued_ownership_label("owned", {"library_sources": ("xbox",)}) == "Played on Xbox"
    assert (
        issued_ownership_label("owned", {"library_sources": ("steam", "playstation", "xbox")})
        == "Steam library · Played on PlayStation and Xbox"
    )
