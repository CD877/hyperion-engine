"""Unit tests for the structured Explanation surface.

Verifies each scorer populates Explanation correctly. The scorer-specific
ranking logic is already covered by test_scorers.py; here we only check
the new structured fields produce the expected shape.
"""

from __future__ import annotations

from datetime import UTC, datetime

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.diversify import normalize_scores
from hyperion.recommender.explanation import Explanation, NeighbourRef, TraitContribution
from hyperion.recommender.scorers import (
    MoodScorer,
    PlaystyleScorer,
    SimilarScorer,
)


def _game(app_id: int = 1, embedding: list[float] | None = None, **kwargs) -> CatalogGame:
    """Minimal CatalogGame for scorer tests — only fields scorers actually read.

    SQLAlchemy ORM state is initialised via the regular constructor; we then
    overwrite the columns we care about. `CatalogGame.__new__` would skip
    that init and break attribute access via the InstrumentedAttribute layer.
    """
    g = CatalogGame()
    g.app_id = app_id
    g.name = kwargs.get("name", f"Game {app_id}")
    g.cover_url = kwargs.get("cover_url", "")
    g.embedding = embedding if embedding is not None else [0.5] * 16
    g.tags = kwargs.get("tags", {})
    g.positive = kwargs.get("positive", 80)
    g.negative = kwargs.get("negative", 20)
    g.hltb_main_hours = kwargs.get("hltb_main_hours", 15.0)
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.avg_playtime_forever = kwargs.get("avg_playtime_forever", 1200)
    return g


def _profile(**kwargs) -> PlayerProfile:
    p = PlayerProfile.__new__(PlayerProfile)
    p.steam_id = 1
    p.computed_at = datetime.now(UTC)
    p.taste_embedding = kwargs.get("taste_embedding", [0.5] * 16)
    p.recent_taste_embedding = kwargs.get("recent_taste_embedding", [])
    p.completionist = kwargs.get("completionist", 0.5)
    p.avg_session_hours = 1.0
    p.stickiness = kwargs.get("stickiness", 0.5)
    p.recency_drift = 0.1
    p.difficulty_seeker = kwargs.get("difficulty_seeker", 0.5)
    p.genre_fingerprint = kwargs.get("genre_fingerprint", {})
    p.session_profile = kwargs.get("session_profile", "medium")
    p.recent_session_profile = kwargs.get("recent_session_profile", "")
    p.inferred_total_sessions = kwargs.get("inferred_total_sessions", 100)
    p.inferred_median_session_hours = kwargs.get("inferred_median_session_hours", 0.5)
    p.inferred_p90_session_hours = kwargs.get("inferred_p90_session_hours", 3.0)
    p.binge_coefficient = kwargs.get("binge_coefficient", 0.5)
    p.achievement_velocity = 1.0
    p.weekday_distribution = kwargs.get("weekday_distribution", [0.143] * 7)
    p.hour_distribution = kwargs.get("hour_distribution", [1 / 24] * 24)
    p.dominant_curve_shape = kwargs.get("dominant_curve_shape", "steady")
    return p


class TestSimilarExplanation:
    def test_populates_neighbours(self) -> None:
        scorer = SimilarScorer(
            top3_embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
            top3_names=["100hrs in A", "50hrs in B", "30hrs in C"],
        )
        results = scorer.score([_game(embedding=[1.0, 0.0, 0.0])], taste_embedding=[1.0] * 3)
        assert len(results) == 1
        exp = results[0].explanation
        assert exp is not None
        assert exp.mode == "similar"
        # All three anchors should appear, sorted by similarity descending in
        # the input order (we don't enforce ordering in the explanation list).
        assert {n.name for n in exp.neighbours} == {
            "100hrs in A",
            "50hrs in B",
            "30hrs in C",
        }
        # Best similarity should match the candidate's raw_score.
        best = max(exp.neighbours, key=lambda n: n.similarity)
        assert best.name == "100hrs in A"
        assert best.similarity == exp.final_score

    def test_to_dict_serialises(self) -> None:
        scorer = SimilarScorer(top3_embeddings=[[1.0, 0.0]], top3_names=["100hrs in A"])
        results = scorer.score([_game(embedding=[1.0, 0.0])], taste_embedding=[1.0, 0.0])
        d = results[0].explanation.to_dict()
        assert d["mode"] == "similar"
        assert "base_score" in d and "final_score" in d
        assert d["neighbours"][0]["name"] == "100hrs in A"
        assert "similarity" in d["neighbours"][0]


class TestPlaystyleExplanation:
    def test_contributions_present(self) -> None:
        scorer = PlaystyleScorer()
        results = scorer.score(
            [_game(tags={"Strategy": 100, "Singleplayer": 50})],
            taste_embedding=[0.5] * 16,
            profile=_profile(genre_fingerprint={"Strategy": 0.6, "Singleplayer": 0.4}),
        )
        exp = results[0].explanation
        assert exp is not None
        assert exp.mode == "playstyle"
        # 5 trait contributions + 1 taste_similarity = 6.
        names = {c.name for c in exp.contributions}
        assert names == {
            "taste_similarity",
            "session_fit",
            "achievement_fit",
            "difficulty_fit",
            "stickiness_fit",
            "tag_overlap",
        }

    def test_tag_overlap_detail_names_matched_tag(self) -> None:
        scorer = PlaystyleScorer()
        results = scorer.score(
            [_game(tags={"Strategy": 100, "Multiplayer": 80})],
            taste_embedding=[0.5] * 16,
            profile=_profile(genre_fingerprint={"Strategy": 1.0}),
        )
        exp = results[0].explanation
        tag_contrib = next(c for c in exp.contributions if c.name == "tag_overlap")
        assert tag_contrib.detail == {"matched_tag": "Strategy"}

    def test_adjustments_record_genre_mismatch(self) -> None:
        # Profile fingerprint with a distinctive tag the candidate doesn't share.
        # tag_idf needs to be provided for _genre_alignment to engage.
        scorer = PlaystyleScorer()
        results = scorer.score(
            [_game(tags={"Action": 100})],
            taste_embedding=[0.5] * 16,
            profile=_profile(genre_fingerprint={"Strategy": 1.0}),
            tag_idf={"Strategy": 1.5, "Action": 1.0},
        )
        exp = results[0].explanation
        alignment_adj = next(a for a in exp.adjustments if a.name == "genre_alignment")
        # Distinctive Strategy tag in profile, no overlap with candidate's
        # distinctive tags → penalty fires.
        assert alignment_adj.applied is True
        assert alignment_adj.factor < 1.0

    def test_no_adjustment_when_genre_aligned(self) -> None:
        scorer = PlaystyleScorer()
        results = scorer.score(
            [_game(tags={"Strategy": 100})],
            taste_embedding=[0.5] * 16,
            profile=_profile(genre_fingerprint={"Strategy": 1.0}),
            tag_idf={"Strategy": 1.5},
        )
        exp = results[0].explanation
        alignment_adj = next(a for a in exp.adjustments if a.name == "genre_alignment")
        assert alignment_adj.applied is False
        assert alignment_adj.factor == 1.0


class TestMoodExplanation:
    def test_uses_recent_taste_when_present(self) -> None:
        scorer = MoodScorer()
        results = scorer.score(
            [_game(embedding=[0.5] * 16)],
            profile=_profile(recent_taste_embedding=[0.5] * 16),
            now=datetime(2026, 5, 11, 22, tzinfo=UTC),
        )
        exp = results[0].explanation
        assert exp.mode == "mood"
        taste_contrib = next(
            c for c in exp.contributions if c.name.endswith("taste_similarity")
        )
        assert taste_contrib.name == "recent_taste_similarity"
        assert taste_contrib.detail == {"using_recent_centroid": True}

    def test_falls_back_to_lifetime_taste(self) -> None:
        scorer = MoodScorer()
        results = scorer.score(
            [_game(embedding=[0.5] * 16)],
            profile=_profile(recent_taste_embedding=[]),
            now=datetime(2026, 5, 11, 22, tzinfo=UTC),
        )
        exp = results[0].explanation
        taste_contrib = next(
            c for c in exp.contributions if c.name.endswith("taste_similarity")
        )
        assert taste_contrib.name == "lifetime_taste_similarity"
        assert taste_contrib.detail == {"using_recent_centroid": False}


class TestExplanationNormalisationConsistency:
    def test_final_score_mirrors_normalised_raw(self) -> None:
        # After normalize_scores, final_score in the explanation must equal
        # raw_score — otherwise the wire response says two different things.
        g1 = _game(app_id=1, embedding=[1.0, 0.0])
        g2 = _game(app_id=2, embedding=[0.0, 1.0])
        scorer = SimilarScorer(top3_embeddings=[[1.0, 0.0]], top3_names=["A"])
        results = scorer.score([g1, g2], taste_embedding=[1.0, 0.0])
        normalize_scores(results)
        for r in results:
            assert r.explanation is not None
            assert r.explanation.final_score == r.raw_score


class TestExplanationDataclass:
    def test_to_dict_handles_empty_lists(self) -> None:
        exp = Explanation(mode="similar", base_score=0.5, final_score=0.5)
        d = exp.to_dict()
        assert d["contributions"] == []
        assert d["neighbours"] == []
        assert d["adjustments"] == []

    def test_to_dict_weighted_is_fit_times_weight(self) -> None:
        exp = Explanation(
            mode="playstyle",
            base_score=0.5,
            final_score=0.5,
            contributions=[
                TraitContribution(name="x", fit=0.8, weight=0.25, label="x")
            ],
        )
        d = exp.to_dict()
        assert d["contributions"][0]["weighted"] == 0.2  # 0.8 * 0.25

    def test_neighbour_serialises_optional_app_id(self) -> None:
        n = NeighbourRef(app_id=None, name="X", similarity=0.5)
        exp = Explanation(
            mode="similar",
            base_score=0.5,
            final_score=0.5,
            neighbours=[n],
        )
        d = exp.to_dict()
        assert d["neighbours"][0]["app_id"] is None
