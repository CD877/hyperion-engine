"""Only a Quick check answer, as the user's testimony, changes ranking; the flag never does."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.affinity import project_affinity
from hyperion.profile.contracts import ProfileSnapshot, ProfileSourceContribution
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.contracts import (
    Candidate,
    PilotFlags,
    RankingInputs,
    RunContext,
    RunRequest,
)
from hyperion.recommender.pipeline import rank_candidates

NOW = datetime(2026, 11, 5, tzinfo=UTC)
V1 = (1.0, 0.0) + (0.0,) * 382
V2 = (0.0, 1.0) + (0.0,) * 382
ENCODER = "synthetic-reviewed"
ASKED = 4  # the short, idle game the card asked about

# The six answers, exactly as the Quick check card stores them (spec section 3.2).
ANSWERS = {
    "still_want_to_play": UserGameState(ASKED, note="Quick check: want to play"),
    "skip": UserGameState(ASKED, note="Quick check: skipped"),
    "played_elsewhere": UserGameState(ASKED, status="played_elsewhere"),
    "finished": UserGameState(ASKED, status="completed"),
    "not_really_a_game": UserGameState(ASKED, excluded=True),
    "not_for_me": UserGameState(ASKED, enjoyment="not_for_me"),
}
HIDES = {
    "played_elsewhere": "reported_played_elsewhere",
    "finished": "explicit_completed",
    "not_really_a_game": "explicit_exclusion",
    "not_for_me": "reported_not_for_me",
}


def feature(app, vector):
    encoded = make_encoder_input(str(app), ("Fighting",))
    return CatalogFeatureData(
        app,
        str(app),
        (("Fighting", 1),),
        (),
        100,
        0.8,
        10.0,
        vector,
        encoded.input_hash,
        encoded.input_hash,
        ENCODER,
        encoded,
    )


FEATURES = [feature(1, V1), feature(2, V1), feature(3, V2), feature(ASKED, V2)]


def inputs(states):
    sources = tuple(
        ProfileSourceContribution(
            f.app_id, 1.0, (("Fighting", 1.0),), (), f.feature_hash, 1.0 if f.app_id == 1 else 0.0
        )
        for f in FEATURES
    )
    snapshot = ProfileSnapshot(
        UUID(int=2), "profile", PlayerProfile(101, NOW), "builder", 1, "catalog", sources
    )
    return RankingInputs(
        UUID(int=1),
        snapshot,
        PreferencesOut(),
        states,
        "catalog",
        0,
        len(states),
        0,
        frozenset(),
        "none",
        NOW,
        None,
        None,
    )


def candidate(app, vector):
    return Candidate(
        app, str(app), vector, ("Fighting",), (), 100, 0.8, 10.0, "unknown", ("familiar",), str(app)
    )


CANDIDATES = (candidate(ASKED, V2), candidate(5, V1), candidate(6, V2), candidate(7, V2))


def run(answer):
    states = {ASKED: ANSWERS[answer]} if answer else {}
    data = inputs(states)
    projection = project_affinity(
        data.profile_snapshot.source_contributions,
        {f.feature_hash: f for f in FEATURES},
        game_states=data.game_states,
        preferences=data.preferences,
        expected_encoder_version=ENCODER,
    )
    request = RunRequest(UUID(int=3), "similar", RunContext(), NOW, scope="either")
    traces = rank_candidates(CANDIDATES, data, request, PilotFlags(), affinity=projection)
    return projection, {t.app_id: t for t in traces}


BASELINE_ANCHORS, BASELINE = run(None)


def test_only_not_for_me_removes_the_game_from_the_taste_anchors():
    for answer in ANSWERS:
        anchors, _ = run(answer)
        if answer == "not_for_me":
            assert anchors.anchors != BASELINE_ANCHORS.anchors
            assert all(ASKED not in a.app_ids for a in anchors.anchors)
        else:
            assert anchors.anchors == BASELINE_ANCHORS.anchors, answer
    assert any(ASKED in a.app_ids for a in BASELINE_ANCHORS.anchors)


@pytest.mark.parametrize("answer", [a for a in ANSWERS if a != "not_for_me"])
def test_the_other_five_answers_change_no_other_games_raw_score(answer):
    _, traces = run(answer)
    for app in (5, 6, 7):
        assert traces[app].base_score == BASELINE[app].base_score, (answer, app)
        assert traces[app].eligible


@pytest.mark.parametrize("answer", list(ANSWERS))
def test_an_answer_hides_the_game_only_when_it_is_testimony_that_hides_it(answer):
    _, traces = run(answer)
    if answer in HIDES:
        assert not traces[ASKED].eligible
        assert traces[ASKED].exclusion_codes == (HIDES[answer],)
    else:
        assert traces[ASKED].eligible and traces[ASKED].exclusion_codes == ()
    assert BASELINE[ASKED].eligible  # observed low play and idleness hid nothing


def test_not_for_me_removes_the_game_from_candidates():
    _, traces = run("not_for_me")
    assert [t.app_id for t in traces.values() if t.eligible] == [5, 6, 7]


def test_no_ranking_module_reads_the_flag_or_the_trajectory_observations():
    from pathlib import Path

    import hyperion.recommender as recommender

    for path in Path(recommender.__file__).parent.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for needle in ("quick_check", "barely_started", "game_trajectory", "hours_total"):
            assert needle not in text, (path.name, needle)
