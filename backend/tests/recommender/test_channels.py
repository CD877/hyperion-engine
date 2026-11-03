"""Synthetic proofs for canonical retrieval; no DB/provider/model dependencies."""

import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.contracts import ProfileSnapshot, ProfileSourceContribution
from hyperion.profile.models import PlayerProfile
from hyperion.recommender import channels
from hyperion.recommender.contracts import Candidate, RankingInputs, RunContext, RunRequest

NOW = datetime(2026, 10, 15, tzinfo=UTC)
IDENTITY = "synthetic-reviewed-encoder"
V1 = (1.0, 0.0) + (0.0,) * 382
V2 = (0.0, 1.0) + (0.0,) * 382


def feature(app, tags=("RPG",), vector=None, name=None):
    name = name or f"Synthetic {app}"
    encoded = make_encoder_input(name, tags)
    return CatalogFeatureData(
        app,
        name,
        tuple((t, 1) for t in tags),
        ("jrpg",) if "JRPG" in tags else (),
        100,
        0.8,
        None,
        vector,
        encoded.input_hash,
        encoded.input_hash if vector else None,
        IDENTITY if vector else None,
        encoded,
    )


def inputs(sources=(), *, membership=None, preferences=None, states=None, synced=NOW):
    profile = PlayerProfile(101, NOW)
    snapshot = ProfileSnapshot(
        UUID(int=2), "profile-v1", profile, "builder-v1", 1, "catalog-v1", sources
    )
    return RankingInputs(
        UUID(int=1),
        snapshot,
        preferences or PreferencesOut(),
        states or {},
        "catalog-v1",
        (preferences or PreferencesOut()).revision,
        0,
        0,
        frozenset(),
        "none",
        synced,
        None,
        membership,
    )


def request(**changes):
    return replace(RunRequest(UUID(int=3), "similar", RunContext(), NOW, scope="either"), **changes)


def source(f, *, weight=1.0, recent=0.0):
    return ProfileSourceContribution(
        f.app_id,
        weight,
        tuple((t, weight) for t, _ in f.tags),
        tuple((t, weight) for t in f.facets),
        f.feature_hash,
        recent,
    )


def candidate(app, channel):
    return Candidate(
        app, str(app), (), ("RPG",), (), 100, 0.8, None, "unknown", (channel,), str(app)
    )


class Repository:
    def __init__(self, rows=(), sources=()):
        self.rows = rows
        self.sources = {f.feature_hash: f for f in sources}
        self.queries = []
        self.saved = ()

    async def load_sources(self, hashes):
        return {h: self.sources[h] for h in hashes if h in self.sources}

    async def fetch(self, query):
        self.queries.append(query)
        rows = [f for f in self.rows if f.app_id not in query.omit_app_ids]
        if query.kind == "vector":
            rows = [f for f in rows if f.embedding is not None]
            rows.sort(
                key=lambda f: (
                    -sum(a * b for a, b in zip(f.embedding, query.vector, strict=True)),
                    f.app_id,
                )
            )
        elif query.kind == "attributes":
            rows = [
                f
                for f in rows
                if set(query.tags) & {t for t, _ in f.tags} or set(query.facets) & set(f.facets)
            ]
            rows.sort(key=lambda f: (-f.reviews, f.app_id))
        elif query.kind == "explore":
            rows.sort(
                key=lambda f: (
                    hashlib.md5(f"{query.sampling_seed}:{f.app_id}".encode()).hexdigest(),
                    -f.reviews,
                    f.app_id,
                )
            )
        else:
            rows.sort(key=lambda f: f.app_id)
        return tuple(rows[query.offset : query.offset + query.limit])

    async def ensure(self, features):
        self.saved = tuple(features)


async def run(repo, data=None, req=None, encoder=IDENTITY):
    return await channels.retrieve_from_repository(
        repo, data or inputs(), req or request(), expected_encoder_version=encoder
    )


def test_fair_union_and_all_duplicate_provenance_even_beyond_cap():
    familiar = [candidate(i, "familiar") for i in range(1, 201)]
    merged = channels.merge_channels(
        {
            "familiar": familiar,
            "interest": [candidate(999, "interest")],
            "recent": [candidate(1, "recent")],
        },
        cap=20,
    )
    assert len(merged) == 20 and 999 in {c.app_id for c in merged}
    assert next(c for c in merged if c.app_id == 1).channels == ("familiar", "recent")
    with pytest.raises(ValueError, match="feature"):
        channels.merge_channels(
            {
                "familiar": [candidate(1, "familiar")],
                "recent": [replace(candidate(1, "recent"), feature_hash="changed")],
            }
        )


@pytest.mark.parametrize(
    "scope,membership,expected",
    [
        ("library", None, set()),
        ("discovery", None, set()),
        ("either", None, {1, 2}),
        ("library", frozenset({1}), {1}),
        ("discovery", frozenset({1}), {2}),
        ("library", frozenset(), set()),
        ("discovery", frozenset(), {1, 2}),
    ],
)
async def test_scope_and_unknown_ownership_rechecked_against_untrusted_repository(
    scope, membership, expected
):
    result = await run(
        Repository([feature(1), feature(2)]), inputs(membership=membership), request(scope=scope)
    )
    assert {c.app_id for c in result.candidates} == expected
    assert all(
        c.ownership
        == ("unknown" if membership is None else "owned" if c.app_id in membership else "unowned")
        for c in result.candidates
    )
    if not expected:
        assert "no_usable_evidence" in result.notes


async def test_states_dismissal_and_minimal_backlog():
    states = {
        i: UserGameState(i, status=status)
        for i, status in [(1, "completed"), (2, "played_elsewhere")]
    }
    states[3] = UserGameState(3, excluded=True)
    states[4] = UserGameState(4, enjoyment="not_for_me")
    data = replace(
        inputs(membership=frozenset(range(1, 9)), states=states),
        active_dismissed_app_ids=frozenset({5}),
    )
    result = await run(
        Repository([feature(i, tags=()) for i in range(1, 9)]),
        data,
        request(scope="library"),
        encoder=None,
    )
    assert {c.app_id for c in result.candidates} == {6, 7, 8}
    assert all(c.embedding == () and "backlog" in c.channels for c in result.candidates)


async def test_affinity_vectors_distinct_and_rejection_removes_source_without_rebuild():
    a, b = feature(10, ("RPG",), V1), feature(11, ("JRPG",), V2)
    data = inputs((source(a, recent=0), source(b, recent=1)), membership=frozenset())
    repo = Repository([feature(20, ("JRPG",), V2)], (a, b))
    await run(repo, data)
    vectors = [q.vector for q in repo.queries if q.kind == "vector"]
    assert V1 in vectors and V2 in vectors and len(set(vectors)) >= 3
    rejected = replace(data, game_states={11: UserGameState(11, enjoyment="not_for_me")})
    repo2 = Repository(repo.rows, (a, b))
    result = await run(repo2, rejected)
    assert all(q.vector != V2 for q in repo2.queries)
    assert all(
        11 not in e.app_ids
        for c in result.candidates
        for e in c.evidence
        if e.kind == "observed_play"
    )


@pytest.mark.parametrize(
    "age,recent_quota", [(timedelta(hours=23), 40), (timedelta(days=2), 0), (timedelta(days=8), 0)]
)
async def test_recent_freshness_and_missing_slot_transfers(age, recent_quota):
    f = feature(10, vector=V1)
    data = inputs((source(f, recent=1),), synced=NOW - age)
    result = await run(Repository([feature(20, vector=V1)], (f,)), data)
    assert result.effective_quotas["recent"] == recent_quota
    assert sum(result.effective_quotas.values()) <= 300
    if age > timedelta(days=1):
        assert "recent_stale" in result.notes or "recent_unavailable" in result.notes


async def test_missing_channels_catalog_fallback_and_interest_transfer():
    result = await run(Repository([feature(i) for i in range(1, 201)]))
    assert result.effective_quotas["explore"] == 120
    assert len(result.candidates) == 120
    assert result.effective_quotas["backlog"] == 0
    assert "catalog_only_fallback" in result.notes
    prefs = PreferencesOut(facet_weights={"jrpg": 2.0})
    result2 = await run(Repository([feature(1, ("JRPG",))]), inputs(preferences=prefs))
    assert result2.effective_quotas["interest"] == 80
    assert "interest" in result2.candidates[0].channels
    with pytest.raises(TypeError):
        result2.effective_quotas["interest"] = 1


async def test_seed_ordinary_forced_replay_mode_and_context():
    rows = [feature(i) for i in range(1, 501)]
    data = inputs()
    ordinary = await run(Repository(rows), data)
    repeat = await run(Repository(rows), data, request(request_id=UUID(int=4)))
    forced = await run(Repository(rows), data, request(force_refresh=True))
    forced2 = await run(Repository(rows), data, request(force_refresh=True, request_id=UUID(int=4)))
    replay = await run(Repository(rows), data, request(force_refresh=True))
    assert ordinary.sampling_seed == repeat.sampling_seed
    assert ordinary.candidates == repeat.candidates
    assert forced.sampling_seed != forced2.sampling_seed
    assert forced.candidates != forced2.candidates and forced.candidates == replay.candidates
    assert (
        await run(Repository(rows), data, request(mode="mood"))
    ).sampling_seed != ordinary.sampling_seed
    assert (
        await run(Repository(rows), data, request(context=RunContext(discovery="familiar")))
    ).sampling_seed != ordinary.sampling_seed
    single = Repository([feature(1)])
    assert len((await run(single, data, request(force_refresh=True))).candidates) == 1


async def test_unverified_vectors_never_escape_and_resource_budget_is_fair():
    f = feature(10, vector=V1)
    bad = replace(feature(20, vector=V1), embedding_encoder_version="wrong")
    repo = Repository([bad], (f,))
    result = await run(repo, inputs((source(f),)))
    assert all(c.embedding == () for c in result.candidates)
    assert result.coverage["familiar"].rejected > 0
    assert result.diagnostics.inspected_rows <= 1200
    assert result.diagnostics.retrieval_queries <= 140
    assert all(q.limit > 0 and q.limit <= 300 for q in repo.queries)


async def test_empty_diagnostics_and_context_cannot_affect_seed():
    result = await run(Repository())
    assert "no_usable_evidence" in result.notes
    assert result.diagnostics.elapsed_ms >= 0
    assert {a.field: a.status for a in result.context_assessments}[
        "available_minutes"
    ] == "not_assessed"
    assert {a.field: a.status for a in result.context_assessments}["energy"] == "not_assessed"
    assert not result.candidates


async def test_compatible_cites_exact_observed_overlap_and_social_is_not_globally_assessed():
    solo = feature(10, ("Singleplayer",))
    coop = feature(11, ("Co-op",))
    repo = Repository([feature(20, ("Singleplayer",))], (solo, coop))
    data = inputs((source(solo), source(coop)))
    result = await run(repo, data, request(context=RunContext(social="solo")), encoder=None)
    citation = next(
        e
        for c in result.candidates
        for e in c.evidence
        if e.evidence_id == "retrieval:compatible:20:attributes"
    )
    assert citation.detail["supporting_app_ids"] == (10,)
    social = next(a for a in result.context_assessments if a.field == "social")
    assert social.status == "not_assessed"


async def test_bad_vector_familiar_budget_preserves_explicit_minority_query():
    observed = feature(10, vector=V1)
    invalid = [
        replace(feature(i, vector=V1), embedding_encoder_version="wrong") for i in range(100, 1000)
    ]
    minority = feature(2000, ("JRPG",))
    repo = Repository([*invalid, minority], (observed,))
    data = inputs((source(observed),), preferences=PreferencesOut(facet_weights={"jrpg": 2.0}))
    result = await run(repo, data)
    assert 2000 in {c.app_id for c in result.candidates}
    assert result.coverage["familiar"].exhausted
    assert result.diagnostics.inspected_rows <= 1200
    assert result.diagnostics.retrieval_queries <= 140
    assert "familiar_retrieval_budget_exhausted" in result.notes


async def test_missing_source_ref_fails_closed_and_rejected_source_needs_no_ref():
    observed = feature(10, vector=V1)
    data = inputs((source(observed),))
    with pytest.raises(ValueError, match="immutable source feature"):
        await run(Repository(), data)
    result = await run(
        Repository(), replace(data, game_states={10: UserGameState(10, enjoyment="not_for_me")})
    )
    assert "no_usable_evidence" in result.notes


async def test_familiar_cites_the_first_spec_that_reaches_a_row_and_never_refetches_it():
    a, b = feature(10, ("RPG",), V1), feature(11, ("JRPG",))
    repo = Repository([feature(20, ("JRPG",), V1), feature(21, ("JRPG",))], (a, b))
    result = await run(repo, inputs((source(a), source(b))))

    def bases(app):
        candidate = next(c for c in result.candidates if c.app_id == app)
        return {
            e.detail["basis"]
            for e in candidate.evidence
            if e.kind == "retrieval" and e.detail["channel"] == "familiar"
        }

    # The vector anchor reaches 20 first; the tag anchor's page omits it and reaches 21.
    assert bases(20) == {"vector"} and bases(21) == {"attributes"}
    attributes = [q for q in repo.queries if q.channel == "familiar" and q.kind == "attributes"]
    assert attributes and all(20 in q.omit_app_ids for q in attributes)


async def test_identical_familiar_vectors_share_one_bounded_query_and_keep_sources():
    a, b = feature(10, ("RPG",), V1), feature(11, ("JRPG",), V1)
    repo = Repository([feature(20, ("JRPG",), V1)], (a, b))
    result = await run(repo, inputs((source(a), source(b))))
    first_pages = [q for q in repo.queries if q.channel == "familiar" and q.offset == 0]
    assert len(first_pages) == 1
    citations = {
        app
        for c in result.candidates
        for e in c.evidence
        if e.kind == "observed_play"
        for app in e.app_ids
    }
    assert citations == {10, 11}


@pytest.mark.parametrize(
    "discovery,base", [("familiar", (120, 0)), ("balanced", (100, 20)), ("adventurous", (80, 40))]
)
async def test_display_independent_full_raw_quotas_and_discovery_variants(discovery, base):
    observed = feature(10, ("Singleplayer", "JRPG"), V1)
    data = inputs(
        (source(observed, recent=1.0),),
        membership=frozenset({20}),
        preferences=PreferencesOut(facet_weights={"jrpg": 2.0}),
    )
    rows = [feature(20, ("Singleplayer", "JRPG"), V1), feature(21, ("Singleplayer", "JRPG"), V1)]
    result = await run(
        Repository(rows, (observed,)), data, request(context=RunContext(discovery=discovery))
    )
    assert dict(result.effective_quotas) == dict(
        zip(channels.CHANNEL_ORDER, (base[0], 40, 40, 40, base[1], 60), strict=True)
    )


@pytest.mark.parametrize(
    "discovery,backlog", [("familiar", 60), ("balanced", 80), ("adventurous", 100)]
)
async def test_library_scope_widens_the_backlog_with_the_explore_slots(discovery, backlog):
    observed = feature(10, ("Singleplayer", "JRPG"), V1)
    rows = [feature(i, ("Singleplayer", "JRPG"), V1) for i in range(20, 24)]
    data = inputs((source(observed, recent=1.0),), membership=frozenset({20, 21, 22, 23}))
    result = await run(
        Repository(rows, (observed,)),
        data,
        request(scope="library", context=RunContext(discovery=discovery)),
    )
    assert result.effective_quotas["explore"] == 0
    assert result.effective_quotas["backlog"] == backlog
    assert sum(result.effective_quotas.values()) == 300
    assert "explore_no_candidates" not in result.notes
    # Discovery scope keeps the explore slots: it is the only scope they can serve.
    discovery_result = await run(
        Repository(rows, (observed,)),
        replace(data, current_owned_app_ids=frozenset()),
        request(scope="discovery", context=RunContext(discovery=discovery)),
    )
    assert discovery_result.effective_quotas["explore"] == backlog - 60
    assert discovery_result.effective_quotas["backlog"] == 0
    # An empty library in library scope has no backlog to widen; familiar takes the slots.
    empty = await run(
        Repository(rows, (observed,)),
        replace(data, current_owned_app_ids=frozenset()),
        request(scope="library", context=RunContext(discovery=discovery)),
    )
    assert empty.effective_quotas["explore"] == 0
    assert empty.effective_quotas["backlog"] == 0
    assert sum(empty.effective_quotas.values()) <= 300


@pytest.mark.parametrize(
    "absent,expected",
    [
        (
            "recent",
            {
                "familiar": 140,
                "recent": 0,
                "compatible": 40,
                "interest": 40,
                "explore": 20,
                "backlog": 60,
            },
        ),
        (
            "compatible",
            {
                "familiar": 100,
                "recent": 40,
                "compatible": 0,
                "interest": 80,
                "explore": 20,
                "backlog": 60,
            },
        ),
        (
            "interest",
            {
                "familiar": 140,
                "recent": 40,
                "compatible": 40,
                "interest": 0,
                "explore": 20,
                "backlog": 60,
            },
        ),
    ],
)
async def test_each_missing_channel_transfers_only_its_fixed_slots(absent, expected):
    observed = feature(10, ("RPG",) if absent == "compatible" else ("Singleplayer", "JRPG"), V1)
    data = inputs(
        (source(observed, recent=0.0 if absent == "recent" else 1.0),),
        membership=frozenset({20}),
        preferences=PreferencesOut(facet_weights={} if absent == "interest" else {"jrpg": 2.0}),
    )
    rows = [feature(20, ("Singleplayer", "JRPG"), V1), feature(21, ("Singleplayer", "JRPG"), V1)]
    result = await run(Repository(rows, (observed,)), data)
    assert dict(result.effective_quotas) == expected
    assert sum(result.effective_quotas.values()) == 300


@pytest.mark.parametrize("status", ["playing", "paused", "dropped"])
async def test_resume_states_remain_eligible(status):
    data = inputs(membership=frozenset({1}), states={1: UserGameState(1, status=status)})
    assert {
        c.app_id
        for c in (await run(Repository([feature(1)]), data, request(scope="library"))).candidates
    } == {1}


async def test_detailed_result_carries_exact_current_affinity():
    accepted = feature(1, ("JRPG",), V1)
    rejected = feature(2, ("RTS",), V2)
    result = await run(
        Repository([feature(10, ("JRPG",), V1)], [accepted, rejected]),
        inputs(
            (source(accepted), source(rejected)),
            states={2: UserGameState(2, enjoyment="not_for_me")},
        ),
    )
    assert result.affinity.supporting_app_ids == (1,)
    assert all(2 not in e.app_ids for e in result.affinity.evidence)
    assert result.affinity.anchors[0].embedding == V1
