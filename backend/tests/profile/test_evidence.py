"""Fixed-date evidence and source-projection regressions; no DB or encoder calls."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from math import log1p

import pytest
from pydantic import TypeAdapter

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.affinity import project_affinity
from hyperion.profile.builder import build_profile_from_data
from hyperion.profile.evidence import describe_unlock_bursts, profile_evidence_out
from hyperion.profile.models import PlayerProfile

NOW = datetime(2026, 10, 15, tzinfo=UTC)


def make_build(count=0, *, current=None, preferences=None):
    games = [
        OwnedGame(app_id=i, playtime_forever=1200 - i, playtime_2weeks=10, updated_at=NOW)
        for i in range(1, count + 1)
    ]
    catalog = [
        CatalogGame(
            app_id=i,
            name=f"Game {i}",
            tags={"RPG" if i == 11 else "Action": 10},
            positive=100,
            negative=0,
            embedding=None,
            hltb_main_hours=None,
        )
        for i in range(1, count + 1)
    ]
    return build_profile_from_data(
        1,
        games,
        [],
        catalog,
        [],
        as_of=NOW,
        declared_inputs=preferences or PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=current,
        tag_idf={},
    )


def test_single_unlock_does_not_measure_a_session():
    result = describe_unlock_bursts([(10, NOW)], NOW)
    assert result["burst_count"] == 1
    assert result["single_unlock_bursts"] == 1
    assert result["observed_spans_seconds"] == (0.0,)
    assert result["session_duration_hours"] is None


def test_unlock_gap_does_not_imply_bounce():
    result = describe_unlock_bursts(
        [(10, NOW - timedelta(days=120)), (10, NOW - timedelta(days=100))], NOW
    )
    assert "bounced" not in result and "completed" not in result
    assert result["session_duration_hours"] is None


def test_duplicates_future_epoch_and_naive_events_are_rejected():
    events = [
        (1, NOW),
        (1, NOW),
        (1, NOW + timedelta(seconds=1)),
        (1, datetime(1970, 1, 1, tzinfo=UTC)),
        (1, NOW.replace(tzinfo=None)),
    ]
    result = describe_unlock_bursts(events, NOW)
    assert result["burst_count"] == 1
    assert result["rejected_event_count"] == 4


def test_original_192_single_160_multiple_bursts_never_have_measured_duration():
    events = []
    for i in range(352):
        start = NOW - timedelta(days=i + 1)
        events.append((i + 1, start))
        if i >= 192:
            events.append((i + 1, start + timedelta(minutes=10)))
    result = describe_unlock_bursts(events, NOW)
    assert result["burst_count"] == 352 and result["single_unlock_bursts"] == 192
    assert result["session_duration_hours"] is None


def test_eleventh_played_title_survives_and_membership_is_distinct_from_history():
    result = make_build(11, current=frozenset({1, 11}))
    assert result.profile.games_owned == 2
    assert len(result.source_contributions) == 11
    assert result.source_contributions[0].base_weight == pytest.approx(log1p(1199))
    assert "RPG" in result.profile.genre_fingerprint
    assert any(11 in a.app_ids and "RPG" in a.tags for a in result.profile.interest_anchors)
    assert result.profile.taste_embedding == ()  # unverified vectors cannot enter affinity
    observations = {o["id"]: o for o in profile_evidence_out(result.profile, "v")["observations"]}
    assert observations["library_engagement_breadth"]["value"] == 1.0
    assert observations["library_engagement_breadth"]["eligible_count"] == 2


def test_unknown_membership_and_empty_achievements_stay_unknown():
    result = make_build(2)
    assert result.profile.games_owned is None
    observations = {o["id"]: o for o in profile_evidence_out(result.profile, "v")["observations"]}
    for name in (
        "library_engagement_breadth",
        "achievement_unlock_ratio",
        "measured_session_duration",
    ):
        assert observations[name]["value"] is None
        assert observations[name]["source_class"] == "unknown"
    empty = make_build(current=frozenset())
    assert empty.profile.games_owned == 0


def test_not_for_me_removes_only_rejected_source_from_lifetime_recent_and_citations():
    result = make_build(11)
    projection = project_affinity(
        result.source_contributions,
        {f.feature_hash: f for f in result.public_features},
        game_states={
            1: UserGameState(1, enjoyment="not_for_me"),
            2: UserGameState(2, status="completed", excluded=True),
        },
        preferences=PreferencesOut(facet_weights={"tactical_rpg": 1.5}),
        expected_encoder_version=None,
    )
    assert 1 not in projection.supporting_app_ids
    assert 2 in projection.supporting_app_ids and 11 in projection.supporting_app_ids
    assert all(1 not in anchor.app_ids for anchor in projection.anchors)
    assert all(1 not in evidence.app_ids for evidence in projection.evidence)
    assert any(e.source == "explicit" for e in projection.evidence)
    assert len(result.source_contributions) == 11


def test_profile_is_deeply_immutable_and_supported_serializer_roundtrips():
    vector = [1.0, 0.0]
    fingerprint = {"RPG": 1.0}
    profile = PlayerProfile(1, NOW, taste_embedding=vector, genre_fingerprint=fingerprint)
    vector[0] = 0
    fingerprint["RPG"] = 0
    assert profile.taste_embedding == (1.0, 0.0)
    assert profile.genre_fingerprint["RPG"] == 1
    with pytest.raises(FrozenInstanceError):
        profile.games_owned = 10
    with pytest.raises(TypeError):
        profile.genre_fingerprint["RPG"] = 0
    adapter = TypeAdapter(PlayerProfile)
    restored = adapter.validate_python(adapter.dump_python(profile, mode="json", warnings="error"))
    assert restored == profile


def test_facet_only_correction_does_not_change_observed_profile():
    first = make_build(2, preferences=PreferencesOut(revision=1, facet_weights={"jrpg": 1.5}))
    second = make_build(2, preferences=PreferencesOut(revision=2, facet_weights={"jrpg": 0.5}))
    assert first == second


def test_verified_vectors_and_per_app_recent_weights_can_remove_one_member():
    from hyperion.catalog.feature_contracts import make_encoder_input

    games = [
        OwnedGame(app_id=1, playtime_forever=600000, playtime_2weeks=10, updated_at=NOW),
        OwnedGame(app_id=2, playtime_forever=100, playtime_2weeks=100, updated_at=NOW),
    ]
    catalogs = []
    for app, axis in ((1, 0), (2, 1)):
        vector = [0.0] * 384
        vector[axis] = 1.0
        encoded = make_encoder_input(f"Game {app}", ["RPG"])
        catalogs.append(
            CatalogGame(
                app_id=app,
                name=f"Game {app}",
                tags={"RPG": 1},
                positive=0,
                negative=0,
                hltb_main_hours=None,
                embedding=vector,
                canonical_input_hash=encoded.input_hash,
                embedding_input_hash=encoded.input_hash,
                embedding_encoder_version="local-test-artifact",
            )
        )
    result = build_profile_from_data(
        1,
        games,
        [],
        catalogs,
        [],
        as_of=NOW,
        declared_inputs=PreferencesOut(),
        expected_encoder_version="local-test-artifact",
        current_owned_app_ids=frozenset({1, 2}),
        tag_idf={},
    )
    # log weights limit dominance: the minority axis remains substantial.
    assert result.profile.taste_embedding[1] > 0.3
    features = {f.feature_hash: f for f in result.public_features}
    current = project_affinity(
        result.source_contributions,
        features,
        game_states={1: UserGameState(1, enjoyment="not_for_me")},
        preferences=PreferencesOut(),
        expected_encoder_version="local-test-artifact",
    )
    assert current.taste_embedding[0] == 0 and current.taste_embedding[1] == pytest.approx(1)
    assert current.recent_taste_embedding[1] == pytest.approx(1)
    assert result.profile.taste_embedding[0] > 0
    stale = project_affinity(
        result.source_contributions,
        features,
        game_states={},
        preferences=PreferencesOut(),
        expected_encoder_version="different-encoder",
    )
    assert stale.taste_embedding == () and stale.genre_fingerprint["RPG"] == 1


def test_confirmed_iana_timezone_converts_raw_utc_across_dst():
    from hyperion.profile.evidence import unlock_distribution_evidence

    # London: March 29 00:30 UTC is 00:30 local; March 30 is 01:30 BST.
    events = [
        (1, datetime(2026, 3, 29, 0, 30, tzinfo=UTC)),
        (1, datetime(2026, 3, 30, 0, 30, tzinfo=UTC)),
    ]
    import zoneinfo

    import tzdata

    assert tzdata.__version__ == "2026.5"
    previous = zoneinfo.TZPATH
    zoneinfo.ZoneInfo.clear_cache()
    zoneinfo.reset_tzpath(())  # Prove installed first-party tzdata fallback on Windows.
    try:
        observed = unlock_distribution_evidence(events, timezone="Europe/London")
    finally:
        zoneinfo.ZoneInfo.clear_cache()
        zoneinfo.reset_tzpath(previous)
    counts = {r.evidence_id: r.detail["value"] for r in observed}
    assert counts["unlock_hour:UTC:0"] == 2
    assert counts["unlock_hour:Europe/London:0"] == 1
    assert counts["unlock_hour:Europe/London:1"] == 1
    assert all(
        "Europe/London" not in r.evidence_id
        for r in unlock_distribution_evidence(events, timezone=None)
    )


def test_known_achievement_denominator_and_observed_percent_are_not_difficulty():
    from hyperion.models.game_achievement_pct import GameAchievementPct
    from hyperion.models.player_unlock import PlayerUnlock

    rows = [
        PlayerUnlock(
            source="steam",
            source_game_key="10",
            api_name="a",
            achieved=True,
            unlock_time=NOW - timedelta(days=1),
            updated_at=NOW,
        ),
        PlayerUnlock(
            source="steam",
            source_game_key="10",
            api_name="b",
            achieved=False,
            unlock_time=None,
            updated_at=NOW,
        ),
    ]
    pcts = [GameAchievementPct(app_id=10, api_name="a", percent=2.5, updated_at=NOW)]
    result = build_profile_from_data(
        1,
        [],
        rows,
        [],
        pcts,
        as_of=NOW,
        declared_inputs=PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=None,
        tag_idf={},
    )
    observations = {o["id"]: o for o in profile_evidence_out(result.profile, "v")["observations"]}
    assert observations["achievement_unlock_ratio"]["value"] == 0.5
    assert observations["achievement_unlock_ratio"]["eligible_count"] == 2
    assert observations["achievement_unlock_ratio"]["coverage"] is None
    assert observations["rare_unlock_exposure"]["value"] == 2.5
    assert observations["rare_unlock_exposure"]["observed_at"] == NOW.isoformat()
    assert observations["unlock_burst_count"]["observed_at"] == NOW.isoformat()
    assert result.profile.difficulty_seeker == 0


def test_builder_emits_trajectory_observations_with_unknowns_for_empty_inputs():
    out = profile_evidence_out(make_build(3).profile, "v")
    ids = {o["id"]: o for o in out["observations"]}
    assert ids["measured_mean_session_minutes"]["value"] is None
    assert ids["adoption_days_since_release"]["limitations"] == ["Release dates are unavailable"]
    assert ids["archetype_games_classified"]["value"] == 0
    assert "session_duration" in out["unavailable"]


def test_builder_classifies_steam_unlocks_and_keeps_distribution_ids():
    from hyperion.models.game_achievement_pct import GameAchievementPct
    from hyperion.models.player_unlock import PlayerUnlock

    rates = list(range(95, 5, -2))[:42]
    unlocks = [
        PlayerUnlock(
            steam_id=1,
            source="steam",
            source_game_key="1",
            api_name=f"a{i}",
            achieved=True,
            unlock_time=NOW - timedelta(days=1947) + timedelta(hours=8 * i),
            updated_at=NOW,
        )
        for i in range(38)
    ]
    unlocks += [
        PlayerUnlock(
            steam_id=1,
            source="steam",
            source_game_key="1",
            api_name=f"a{i}",
            achieved=False,
            updated_at=NOW,
        )
        for i in range(38, 42)
    ]
    pcts = [
        GameAchievementPct(app_id=1, api_name=f"a{i}", percent=r, updated_at=NOW)
        for i, r in enumerate(rates)
    ]
    games = [
        OwnedGame(
            app_id=1,
            playtime_forever=7488,
            playtime_2weeks=0,
            rtime_last_played=NOW,
            updated_at=NOW,
        )
    ]
    catalog = [
        CatalogGame(
            app_id=1,
            name="Tekken 7",
            tags={"Fighting": 10, "3D Fighter": 5},
            positive=10,
            negative=0,
            embedding=None,
            hltb_main_hours=None,
        )
    ]
    result = build_profile_from_data(
        1,
        games,
        unlocks,
        catalog,
        pcts,
        as_of=NOW,
        declared_inputs=PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=frozenset({1}),
        tag_idf={},
    )
    ids = {r.evidence_id: r for r in result.profile.evidence}
    assert ids["archetype_mix:all:front_loaded_long_tail"].detail["value"] == 1
    assert ids["first_plays:2021:steam"].detail["value"] == 1
    assert any(k.startswith("unlock_weekday:UTC:") for k in ids)
    assert ids["rejected_unlock_events"].source == "steam_unlock"
    assert ids["game_trajectory:app:1"].kind == "game_trajectory"
    assert ids["game_trajectory:app:1"].detail["archetype"] == "front_loaded_long_tail"
    public = {o["id"] for o in profile_evidence_out(result.profile, "v")["observations"]}
    assert "game_trajectory:app:1" not in public


def test_public_fixture_matches_real_producer_and_has_no_private_vectors():
    import json
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[3] / "docs/contracts/fixtures/evidence-v1.json"
    actual = profile_evidence_out(
        make_build(11, current=frozenset({1, 11})).profile, "synthetic-evidence-v1"
    )
    assert actual == json.loads(fixture.read_text(encoding="utf-8"))
    encoded = json.dumps(actual)
    for private in (
        "embedding",
        "base_weight",
        "recent_weight",
        "inferred_median_session_hours",
        "score",
    ):
        assert private not in encoded
    keys = {
        "id",
        "label",
        "value",
        "unit",
        "source_class",
        "sample_size",
        "eligible_count",
        "coverage",
        "source",
        "observed_at",
        "time_coverage",
        "computation_version",
        "limitations",
    }
    assert all(set(row) == keys for row in actual["observations"])


def test_missing_playtime_for_current_member_keeps_breadth_unknown():
    result = make_build(1, current=frozenset({1, 2}))
    rows = {r["id"]: r for r in profile_evidence_out(result.profile, "v")["observations"]}
    assert rows["library_engagement_breadth"]["value"] is None


def test_invalid_timezone_does_not_invent_local_time_or_fail_profile():
    from hyperion.profile.evidence import unlock_distribution_evidence

    refs = unlock_distribution_evidence([(1, NOW)], timezone="Unknown/Unsupported")
    assert any(
        r.evidence_id == "local_unlock_distribution" and r.detail["value"] is None for r in refs
    )
    assert all(":UTC:" in r.evidence_id for r in refs if r.detail["value"] is not None)


def test_measured_session_observation_removes_session_duration_from_unavailable():
    from dataclasses import replace

    from hyperion.profile.evidence import observation

    base = make_build(2).profile
    measured = observation(
        "measured_mean_session_minutes",
        "Typical session",
        81.0,
        unit="minutes",
        source="playstation_play_history",
        sample_size=12,
        source_class="measured",
    )
    kept = tuple(r for r in base.evidence if r.evidence_id != "measured_mean_session_minutes")
    out = profile_evidence_out(replace(base, evidence=(*kept, measured)), "v")
    assert out["unavailable"] == ["difficulty_preference"]
    row = next(o for o in out["observations"] if o["id"] == "measured_mean_session_minutes")
    assert row["source_class"] == "measured"
    assert "session_duration" in profile_evidence_out(base, "v")["unavailable"]


def test_distribution_source_is_parameterised():
    from hyperion.profile.evidence import unlock_distribution_evidence

    refs = unlock_distribution_evidence([(1, NOW)], timezone=None, source="connected_unlock")
    assert {r.source for r in refs} == {"connected_unlock"}


def test_captured_result_serializes_hydrates_and_cannot_be_mutated():
    from hyperion.profile.contracts import ProfileBuildResult

    result = make_build(11)
    adapter = TypeAdapter(ProfileBuildResult)
    restored = adapter.validate_json(adapter.dump_json(result, warnings="error"))
    assert restored == result
    with pytest.raises(TypeError):
        restored.profile.evidence[0].detail["value"] = 999
    with pytest.raises(FrozenInstanceError):
        restored.profile.interest_anchors[0].app_ids = (999,)


def test_no_unlock_import_does_not_claim_zero_observed_bursts():
    observations = {
        o["id"]: o for o in profile_evidence_out(make_build().profile, "v")["observations"]
    }
    assert observations["unlock_burst_count"]["value"] is None


def test_exact_observed_burst_span_is_retained_without_public_private_details():
    from hyperion.models.player_unlock import PlayerUnlock

    rows = [
        PlayerUnlock(
            source="steam",
            source_game_key="10",
            api_name=str(i),
            achieved=True,
            unlock_time=NOW - timedelta(minutes=10 * i),
            updated_at=NOW,
        )
        for i in range(2)
    ]
    result = build_profile_from_data(
        1,
        [],
        rows,
        [],
        [],
        as_of=NOW,
        declared_inputs=PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=None,
        tag_idf={},
    )
    burst = next(ref for ref in result.profile.evidence if ref.evidence_id == "unlock_burst_count")
    assert burst.detail["observed_spans_seconds"] == (600.0,)
    assert "observed_spans_seconds" not in str(profile_evidence_out(result.profile, "v"))


def test_current_public_interests_apply_corrections_and_include_independent_declarations():
    result = make_build(11)
    affinity = project_affinity(
        result.source_contributions,
        {f.feature_hash: f for f in result.public_features},
        game_states={11: UserGameState(11, enjoyment="not_for_me")},
        preferences=PreferencesOut(revision=3, facet_weights={"tactical_rpg": 1.5}),
        expected_encoder_version=None,
    )
    output = profile_evidence_out(result.profile, "v", affinity=affinity)
    assert not any(i["facet"] == "RPG" for i in output["interests"])
    assert {
        "facet": "tactical_rpg",
        "source": "explicit",
        "supporting_title_count": 0,
        "evidence_ids": ["pref:3:tactical_rpg"],
    } in output["interests"]
    assert any(i["facet"] == "RPG" for i in profile_evidence_out(result.profile, "v")["interests"])


def test_legacy_snapshot_without_schema_is_not_reinterpreted_as_new_evidence():
    legacy = TypeAdapter(PlayerProfile).validate_python(
        {
            "steam_id": 1,
            "computed_at": NOW,
            "avg_session_hours": 0.75,
            "inferred_median_session_hours": 0.5,
        }
    )
    assert legacy.profile_schema_version == "legacy-v0"
    assert not profile_evidence_out(legacy, "old-run")["observations"]
    assert make_build(1).profile.profile_schema_version == "evidence-v1"
