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
        assert compute_completionist(0, 0) == 0.0

    def test_clamped_at_one(self) -> None:
        # achieved > total shouldn't happen, but clamp defensively
        assert compute_completionist(60, 50) == 1.0


class TestStickiness:
    def test_all_played(self) -> None:
        assert compute_stickiness(10, 10) == 1.0

    def test_half_played(self) -> None:
        assert compute_stickiness(5, 10) == pytest.approx(0.5)

    def test_no_games_owned(self) -> None:
        assert compute_stickiness(0, 0) == 0.0


class TestRecencyDrift:
    def test_all_recent(self) -> None:
        assert compute_recency_drift(100, 100) == 1.0

    def test_none_recent(self) -> None:
        assert compute_recency_drift(0, 500) == 0.0

    def test_no_playtime(self) -> None:
        assert compute_recency_drift(0, 0) == 0.0

    def test_partial(self) -> None:
        assert compute_recency_drift(60, 300) == pytest.approx(0.2)


class TestDifficultySeeker:
    def test_very_rare_achievements(self) -> None:
        # 2% global unlock → high difficulty score
        assert compute_difficulty_seeker(2.0) == pytest.approx(0.98)

    def test_easy_achievements(self) -> None:
        # 90% global unlock → low difficulty score
        assert compute_difficulty_seeker(90.0) == pytest.approx(0.1)

    def test_clamped(self) -> None:
        assert compute_difficulty_seeker(0.0) == 1.0
        assert compute_difficulty_seeker(100.0) == 0.0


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


class TestSessionProfile:
    def test_short(self) -> None:
        assert compute_session_profile(0.3) == "short"

    def test_medium(self) -> None:
        assert compute_session_profile(1.0) == "medium"

    def test_long(self) -> None:
        assert compute_session_profile(3.0) == "long"

    def test_marathon(self) -> None:
        assert compute_session_profile(6.0) == "marathon"


class TestAvgSessionHours:
    def test_basic(self) -> None:
        # 120 minutes / 60 / 2 sessions = 1 hour
        assert compute_avg_session_hours(120, 2) == pytest.approx(1.0)

    def test_zero_sessions(self) -> None:
        assert compute_avg_session_hours(300, 0) == 0.0
