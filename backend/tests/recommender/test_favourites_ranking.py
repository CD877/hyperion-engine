"""Declared favourites in retrieval, Similar scoring and eligibility (spec §7.6)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from hyperion.evaluation.adapters import FrozenRepository
from hyperion.favourites.anchor import favourite_anchor
from hyperion.favourites.contracts import DeclaredFavourite
from hyperion.preferences.contracts import UserGameState
from hyperion.recommender.contracts import PilotFlags
from hyperion.recommender.pipeline import rank_candidates
from hyperion.recommender.run_adapter import build_generated_run
from tests.recommender import test_channels as ch
from tests.recommender import test_pipeline_parity as pp


def declared(app, name=None, keys=("top_five",)):
    return DeclaredFavourite(app, keys, pp.NOW, name or str(app))


def fav_data(favs, features=(), states=None):
    return replace(pp.data(features, states=states), favourites=tuple(favs))


def rank_with(candidates, inputs, *, features=(), fav_features=(), request=None):
    anchors = tuple(
        a
        for f in fav_features
        if (a := favourite_anchor(f, tag_idf={}, expected_encoder_version=pp.ENCODER)) is not None
    )
    projection = replace(pp.affinity(inputs, features), favourite_anchors=anchors)
    return rank_candidates(
        tuple(candidates), inputs, request or pp.req(), PilotFlags(), affinity=projection
    )


def by_app(traces):
    return {t.app_id: t for t in traces}


def kinds(trace):
    return [r.kind for r in trace.evidence_refs]


class FavRepository(ch.Repository):
    def __init__(self, rows=(), sources=(), apps=None):
        super().__init__(rows, sources)
        self.apps = apps or {}
        self.load_calls = []

    async def load_apps(self, app_ids):
        wanted = tuple(app_ids)
        self.load_calls.append(wanted)
        return {a: self.apps[a] for a in wanted if a in self.apps}


def fav_inputs(*favs, states=None):
    return replace(ch.inputs(states=states), favourites=tuple(favs))


async def test_no_favourites_trace_identical():
    candidates = [pp.cand(60, vector=pp.V1), pp.cand(61, ("Unrelated",), vector=pp.V2)]
    features = (pp.feature(1, ("RPG",), pp.V1),)
    before = pp.rank(candidates, pp.data(features), features=features)
    inputs = fav_data((), features)
    after = rank_with(candidates, inputs, features=features)
    assert before == after
    assert pp.affinity(inputs, features).favourite_anchors == ()


async def test_favourite_adds_interest_spec():
    fav = ch.feature(50, ("JRPG",))
    repo = FavRepository([ch.feature(1, ("JRPG",)), fav], apps={50: fav})
    result = await ch.run(repo, fav_inputs(declared(50, "Synthetic 50")))
    assert repo.load_calls == [(50,)]
    interest = [q for q in repo.queries if q.channel == "interest"]
    assert interest and interest[0].kind == "attributes" and interest[0].facets == ("jrpg",)
    other = next(c for c in result.candidates if c.app_id == 1)
    assert "interest" in other.channels
    citation = next(e for e in other.evidence if e.evidence_id.startswith("retrieval:interest:"))
    assert citation.detail["favourite_app_ids"] == (50,)
    assert 50 in {f.app_id for f in repo.saved}


async def test_interest_quota_kept_with_favourites_only():
    fav = ch.feature(50, ("JRPG",))
    repo = FavRepository([ch.feature(1, ("JRPG",))], apps={50: fav})
    result = await ch.run(repo, fav_inputs(declared(50, "Synthetic 50")))
    assert result.effective_quotas["interest"] == 80
    assert sum(result.effective_quotas.values()) <= 300


async def test_two_favourites_reaching_one_game_keep_both_citations():
    first = ch.feature(50, ("Souls-like",), ch.V1)
    second = ch.feature(51, ("Souls-like",), ch.V2)
    repo = FavRepository([ch.feature(1, ("Souls-like",), ch.V1)], apps={50: first, 51: second})
    result = await ch.run(repo, fav_inputs(declared(50), declared(51)))
    other = next(c for c in result.candidates if c.app_id == 1)
    ids = {
        app
        for e in other.evidence
        if e.evidence_id.startswith("retrieval:interest:")
        for app in e.detail.get("favourite_app_ids", ())
    }
    assert ids == {50, 51}


async def test_not_for_me_favourite_has_no_anchor():
    fav = ch.feature(50, ("JRPG",))
    repo = FavRepository([ch.feature(1, ("JRPG",))], apps={50: fav})
    states = {50: UserGameState(50, enjoyment="not_for_me")}
    result = await ch.run(repo, fav_inputs(declared(50, "Synthetic 50"), states=states))
    assert result.affinity.favourite_anchors == ()
    assert not [q for q in repo.queries if q.channel == "interest"]


async def test_withdrawn_or_unloaded_favourite_has_no_anchor():
    repo = FavRepository([ch.feature(1, ("JRPG",))], apps={})
    result = await ch.run(repo, fav_inputs(declared(50)))
    assert result.affinity.favourite_anchors == ()
    assert not [q for q in repo.queries if q.channel == "interest"]


async def test_frozen_repository_loads_apps():
    rows = (ch.feature(1), ch.feature(50))
    repo = FrozenRepository(rows, ch.inputs(), ch.request(), (), expected_encoder_version=None)
    assert set(await repo.load_apps([50, 99])) == {50}


async def test_favourite_itself_excluded_with_its_ref():
    fav = pp.feature(50, ("RPG",), pp.V1)
    inputs = fav_data([declared(50)])
    traces = rank_with(
        [pp.cand(50, vector=pp.V1), pp.cand(60, vector=pp.V1)], inputs, fav_features=[fav]
    )
    trace = by_app(traces)[50]
    assert not trace.eligible and trace.exclusion_codes == ("declared_favourite",)
    (ref,) = trace.evidence_refs
    assert (ref.evidence_id, ref.kind, ref.source, ref.app_ids) == (
        "fav:50",
        "declared_favourite",
        "user_report",
        (50,),
    )
    run = build_generated_run(traces, inputs, pp.req(), notes=(), sampling_seed="s")
    assert run.exclusions_summary["declared_favourite"] == 1
    assert by_app(traces)[60].eligible


@pytest.mark.parametrize("status", ["unknown", "unplayed", "dropped"])
async def test_favourite_with_any_other_reported_status_is_still_excluded(status):
    inputs = fav_data([declared(50)], states={50: UserGameState(50, status=status)})
    trace = by_app(rank_with([pp.cand(50, vector=pp.V1)], inputs))[50]
    assert not trace.eligible and trace.exclusion_codes == ("declared_favourite",)


@pytest.mark.parametrize("status", ["playing", "paused"])
async def test_playing_or_paused_favourite_stays_a_resumable_pick(status):
    fav = pp.feature(50, ("RPG",), pp.V1)
    inputs = fav_data([declared(50)], states={50: UserGameState(50, status=status)})
    traces = rank_with(
        [pp.cand(50, vector=pp.V1), pp.cand(60, vector=pp.V1)], inputs, fav_features=[fav]
    )
    trace = by_app(traces)[50]
    assert trace.eligible and trace.exclusion_codes == ()
    run = build_generated_run(traces, inputs, pp.req(), notes=(), sampling_seed="s")
    assert "declared_favourite" not in run.exclusions_summary


@pytest.mark.parametrize("name", ["50", None])
async def test_eligible_favourite_never_supports_or_cites_itself(name):
    own = pp.feature(50, ("RPG",), pp.V1)
    other = pp.feature(51, ("RPG",), pp.V2)
    # The helper fills a missing name, so build the unloaded-name case directly.
    declared_own = DeclaredFavourite(50, ("top_five",), pp.NOW, name)
    inputs = fav_data(
        [declared_own, declared(51)], states={50: UserGameState(50, status="playing")}
    )
    traces = by_app(
        rank_with(
            [pp.cand(50, vector=pp.V1), pp.cand(60, vector=pp.V1)],
            inputs,
            fav_features=[own, other],
        )
    )
    trace = traces[50]
    assert trace.eligible
    # Its own anchor is not in its Similar max: V1 against the other favourite's V2 is 0.
    assert trace.features["anchor_cosine"] == pytest.approx(0.0)
    # Nothing but its own catalog row names it, and no declaration of it is cited.
    naming = {r.kind for r in trace.evidence_refs if 50 in r.app_ids}
    assert naming <= {"catalog_candidate"}
    assert "fav:50" not in {r.evidence_id for r in trace.evidence_refs}
    # Control: a different game on the same vector does cite the favourite.
    assert traces[60].features["anchor_cosine"] == pytest.approx(1.0)
    assert "fav:50" in {r.evidence_id for r in traces[60].evidence_refs}


async def test_not_for_me_favourite_carries_both_codes_in_order():
    states = {50: UserGameState(50, enjoyment="not_for_me")}
    inputs = fav_data([declared(50)], states=states)
    traces = rank_with([pp.cand(50)], inputs)
    assert by_app(traces)[50].exclusion_codes == ("reported_not_for_me", "declared_favourite")


async def test_edition_not_excluded_and_not_supported():
    fav = pp.feature(50, ("RPG",), pp.V1)
    inputs = fav_data([declared(50, "Elden Ring")])
    edition = replace(pp.cand(51, vector=pp.V1), name="Elden Ring Deluxe Edition")
    trace = by_app(rank_with([edition], inputs, fav_features=[fav]))[51]
    assert trace.eligible
    assert "declared_favourite" not in kinds(trace)


async def test_similar_max_includes_favourite_anchor():
    fav = pp.feature(50, ("RPG",), pp.V1)
    inputs = fav_data([declared(50, "Fifty")])
    traces = by_app(
        rank_with(
            [pp.cand(60, vector=pp.V1), pp.cand(61, vector=pp.V2)], inputs, fav_features=[fav]
        )
    )
    assert traces[60].features["anchor_cosine"] == pytest.approx(1.0)
    ref = next(r for r in traces[60].evidence_refs if r.kind == "declared_favourite")
    assert ref.app_ids == (50,) and ref.detail["name"] == "Fifty"
    assert "observed_affinity" not in kinds(traces[60])
    assert traces[61].features["anchor_cosine"] == pytest.approx(0.0)
    assert "declared_favourite" not in kinds(traces[61])
    assert traces[60].base_score > traces[61].base_score


@pytest.mark.parametrize("mode", ["playstyle", "mood"])
async def test_playstyle_and_mood_unchanged(mode):
    fav = pp.feature(50, ("RPG",), pp.V1)
    candidates = [pp.cand(60, vector=pp.V1), pp.cand(61, ("Unrelated",), vector=pp.V2)]
    request = pp.req(mode=mode)
    plain = by_app(rank_with(candidates, fav_data(()), request=request))
    shaped = by_app(
        rank_with(candidates, fav_data([declared(50)]), fav_features=[fav], request=request)
    )
    for app in (60, 61):
        assert shaped[app].base_score == plain[app].base_score
        assert shaped[app].features == plain[app].features
        assert "declared_favourite" not in kinds(shaped[app])


async def test_observed_claim_never_cites_favourite_only_title():
    observed = (pp.feature(1, ("RPG",), pp.V2),)
    fav = pp.feature(50, ("RPG",), pp.V1)
    inputs = fav_data([declared(50)], observed)
    trace = by_app(
        rank_with(
            [pp.cand(60, ("Unrelated",), vector=pp.V1)],
            inputs,
            features=observed,
            fav_features=[fav],
        )
    )[60]
    assert "observed_affinity" not in kinds(trace)
    cited = {
        app for r in trace.evidence_refs if r.kind != "declared_favourite" for app in r.app_ids
    }
    assert 50 not in cited
    assert next(r for r in trace.evidence_refs if r.kind == "declared_favourite").app_ids == (50,)


async def test_native_row_declares_and_cites():
    native = replace(pp.feature(5, ("RPG",), pp.V1), app_id=-5, catalog_id="playstation:slug")
    inputs = fav_data([declared(-5, "Native Game")])
    trace = by_app(rank_with([pp.cand(60, vector=pp.V1)], inputs, fav_features=[native]))[60]
    ref = next(r for r in trace.evidence_refs if r.kind == "declared_favourite")
    assert ref.evidence_id == "fav:-5" and ref.app_ids == () and ref.detail["name"] == "Native Game"
