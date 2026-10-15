"""Unit tests for profile trait computation functions."""

import pytest

from hyperion.profile.traits import (
    compute_avg_session_hours,
    compute_completionist,
    compute_difficulty_seeker,
    compute_genre_fingerprint,
    compute_recency_drift,
    compute_session_profile,
    compute_stickiness,
)


class TestCompletionist:
    def test_full_completion(self) -> None:
        assert compute_completionist(50, 50) == 1.0

    def test_partial(self) -> None:
        assert compute_completionist(25, 100) == pytest.approx(0.25)

    def test_zero_total(self) -> None:
        assert compute_completionist(0, 0) is None

    def test_clamped_at_one(self) -> None:
        # achieved > total shouldn't happen, but clamp defensively
        assert compute_completionist(60, 50) == 1.0


class TestStickiness:
    def test_all_played(self) -> None:
        assert compute_stickiness(10, 10) == 1.0

    def test_half_played(self) -> None:
        assert compute_stickiness(5, 10) == pytest.approx(0.5)

    def test_no_games_owned(self) -> None:
        assert compute_stickiness(0, 0) is None


class TestRecencyDrift:
    def test_all_recent(self) -> None:
        assert compute_recency_drift(100, 100) == 1.0

    def test_none_recent(self) -> None:
        assert compute_recency_drift(0, 500) == 0.0

    def test_no_playtime(self) -> None:
        assert compute_recency_drift(0, 0) is None

    def test_partial(self) -> None:
        assert compute_recency_drift(60, 300) == pytest.approx(0.2)


class TestDifficultySeeker:
    def test_very_rare_achievements(self) -> None:
        # 2% global unlock → high difficulty score
        assert compute_difficulty_seeker(2.0) is None

    def test_easy_achievements(self) -> None:
        # 90% global unlock → low difficulty score
        assert compute_difficulty_seeker(90.0) is None

    def test_clamped(self) -> None:
        assert compute_difficulty_seeker(0.0) is None
        assert compute_difficulty_seeker(100.0) is None


class TestGenreFingerprint:
    def test_top_n_normalised(self) -> None:
        tags = {"RPG": 300, "Action": 200, "Indie": 100}
        fp = compute_genre_fingerprint(tags, top_n=3)
        assert set(fp.keys()) == {"RPG", "Action", "Indie"}
        assert sum(fp.values()) == pytest.approx(1.0, abs=0.001)
        assert fp["RPG"] > fp["Action"] > fp["Indie"]

    def test_top_n_truncates(self) -> None:
        tags = {"A": 100, "B": 90, "C": 80, "D": 70}
        fp = compute_genre_fingerprint(tags, top_n=2)
        assert len(fp) == 2
        assert "A" in fp and "B" in fp

    def test_empty_input(self) -> None:
        assert compute_genre_fingerprint({}) == {}

    def test_all_zero_playtime(self) -> None:
        assert compute_genre_fingerprint({"X": 0, "Y": 0}) == {}

    def test_idf_reranks_selection(self) -> None:
        # Singleplayer dominates raw playtime but IDF 0.4 (ubiquitous tag).
        # Fighting is rarer but rarer-tag IDF 1.8. With top_n=2 and IDF,
        # Fighting should beat Multiplayer for the second slot.
        tags = {"Singleplayer": 1000, "Multiplayer": 400, "Fighting": 300}
        idf = {"Singleplayer": 0.4, "Multiplayer": 1.0, "Fighting": 1.8}
        # Raw: Singleplayer, Multiplayer (Multiplayer wins slot 2 with 400 > 300).
        raw_fp = compute_genre_fingerprint(tags, top_n=2)
        assert "Multiplayer" in raw_fp
        assert "Fighting" not in raw_fp
        # IDF: Singleplayer × 0.4 = 400, Multiplayer × 1.0 = 400, Fighting × 1.8 = 540.
        # Fighting should now take the top slot; then between Singleplayer and
        # Multiplayer (both at 400), sort order tiebreak decides — we only care
        # Fighting is in.
        idf_fp = compute_genre_fingerprint(tags, top_n=2, tag_idf=idf)
        assert "Fighting" in idf_fp

    def test_idf_weights_stay_raw_playtime_share(self) -> None:
        # Weights are normalised raw playtime, not raw × idf. This prevents
        # double-IDF in the downstream Playstyle scorer.
        tags = {"Fighting": 300, "Strategy": 200}
        idf = {"Fighting": 2.0, "Strategy": 1.0}
        fp = compute_genre_fingerprint(tags, top_n=2, tag_idf=idf)
        # Raw share: Fighting 300/500=0.6, Strategy 200/500=0.4. If IDF
        # leaked into weights, Fighting would be 600/(600+200)=0.75.
        assert fp["Fighting"] == pytest.approx(0.6, abs=0.001)
        assert fp["Strategy"] == pytest.approx(0.4, abs=0.001)

    def test_idf_missing_tag_defaults_to_one(self) -> None:
        # Tag not in idf map should be treated as IDF 1.0 — not 0 (which would
        # silently drop it from selection).
        tags = {"Known": 100, "Unknown": 90}
        idf = {"Known": 2.0}  # Unknown has no entry
        fp = compute_genre_fingerprint(tags, top_n=2, tag_idf=idf)
        # Known: 100 × 2.0 = 200. Unknown: 90 × 1.0 = 90. Both selected.
        assert set(fp.keys()) == {"Known", "Unknown"}


class TestSessionProfile:
    def test_short(self) -> None:
        assert compute_session_profile(0.3) == "unknown"

    def test_medium(self) -> None:
        assert compute_session_profile(1.0) == "unknown"

    def test_long(self) -> None:
        assert compute_session_profile(3.0) == "unknown"

    def test_marathon(self) -> None:
        assert compute_session_profile(6.0) == "unknown"


class TestAvgSessionHours:
    def test_basic(self) -> None:
        # An invented session count supplies no measured duration.
        assert compute_avg_session_hours(120, 2) is None

    def test_zero_sessions(self) -> None:
        assert compute_avg_session_hours(300, 0) is None


def test_missing_denominators_are_unknown_and_legacy_inferences_are_disabled():
    assert compute_completionist(0, 0) is None
    assert compute_stickiness(0, 0) is None
    assert compute_recency_drift(0, 0) is None
    assert compute_avg_session_hours(1000, 22) is None
    assert compute_difficulty_seeker(2.0) is None
    assert compute_session_profile(None) == "unknown"
