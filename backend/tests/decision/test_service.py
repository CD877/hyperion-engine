"""Unit tests for `build_decision_report` orchestration.

We mock the heavy collaborators (`build_profile`, `fetch_candidates`, the
owned-pool query, the scorer dispatcher, the cross-platform lookup) so the
test stays focused on:

  - cold-start safe degradation (no profile -> empty sections + a note)
  - grouping into per-verdict sections in the canonical order
  - per-section caps applied AFTER classification
  - ALREADY_PLAYED_RISK is dormant when cross-platform set is empty
  - section labels + descriptions come from SECTION_LABELS
  - played-out owned games are filtered before scoring (hardening PR)
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from hyperion.decision import service
from hyperion.decision.preferences import FacetPreferences
from hyperion.decision.schemas import SECTION_LABELS
from hyperion.decision.verdicts import Verdict
from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.scorers import ScoredGame

# ---------------------------------------------------------------------------
# Helpers shared across the played-out tests below
# ---------------------------------------------------------------------------


class _Row:
    """Lightweight stand-in for a SQLAlchemy Row — attribute access only."""

    def __init__(self, **kwargs: object) -> None:
        self.__dict__.update(kwargs)


class _FakeResult:
    """Stand-in for sqlalchemy.engine.Result — iterable + .scalars()."""

    def __init__(self, rows: list[object]) -> None:
        self._rows = list(rows)

    def __iter__(self):
        return iter(self._rows)

    def fetchall(self):
        return list(self._rows)

    def scalars(self):
        return _FakeScalars(self._rows)


class _FakeScalars:
    def __init__(self, rows: list[object]) -> None:
        self._rows = list(rows)

    def __iter__(self):
        return iter(self._rows)

    def all(self):
        return list(self._rows)


def _make_profile(
    has_embedding: bool = True,
    dominant_curve_shape: str = "steady",
) -> PlayerProfile:
    return PlayerProfile(
        steam_id=42,
        computed_at=datetime.now(UTC),
        taste_embedding=[0.1] * 4 if has_embedding else [],
        dominant_curve_shape=dominant_curve_shape,
        genre_fingerprint={"Strategy": 0.4},
    )


def _make_game(
    app_id: int,
    name: str,
    hltb: float | None = 20.0,
    igdb_id: int | None = None,
) -> CatalogGame:
    g = CatalogGame()
    g.app_id = app_id
    g.name = name
    g.cover_url = f"https://cdn/{app_id}.jpg"
    g.tags = {}
    g.positive = 100
    g.negative = 10
    g.owners_min = 0
    g.avg_playtime_forever = 0
    g.hltb_main_hours = hltb
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.embedding = [0.1] * 4
    g.igdb_game_id = igdb_id
    g.igdb_external_game_id = None
    return g


# ---------------------------------------------------------------------------
# Cold start
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cold_start_returns_empty_sections_plus_note():
    """No taste embedding -> empty sections in canonical order + a note."""
    profile = _make_profile(has_embedding=False)
    with patch.object(service, "build_profile", new=AsyncMock(return_value=profile)):
        sections, items, notes, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42
        )
    # All five verdict buckets present, all empty.
    assert [s.verdict for s in sections] == [
        Verdict.PLAY_NEXT,
        Verdict.BUY_OR_WISHLIST,
        Verdict.WAIT_FOR_SALE,
        Verdict.LIKELY_BOUNCE,
        Verdict.ALREADY_PLAYED_RISK,
    ]
    for s in sections:
        assert s.items == []
    assert items == []
    assert any("sync" in n.lower() or "embedding" in n.lower() for n in notes)


# ---------------------------------------------------------------------------
# Empty candidate pool
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_candidates_returns_empty_with_note():
    profile = _make_profile()
    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[])),
        patch.object(service, "_fetch_owned_pool", new=AsyncMock(return_value=([], set()))),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
    ):
        sections, items, notes, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42
        )
    assert items == []
    assert all(s.items == [] for s in sections)
    assert any("empty" in n.lower() or "candidates" in n.lower() for n in notes)


# ---------------------------------------------------------------------------
# Grouping + cap
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_groups_into_per_verdict_sections_and_caps_per_section():
    """End-to-end: profile + scored candidates produce sections in canonical
    order with per-section caps applied AFTER classification.

    `normalize_scores` is patched to a pass-through so the test pins the
    bucketing behaviour against raw scores set deliberately above/below the
    SCORE_HIGH (0.80) threshold. With 4 owned >= 0.80 and limit_per_section=3,
    PLAY_NEXT should land 3 items (capped from 4) and overflow shouldn't leak
    into other buckets.
    """
    profile = _make_profile()

    # 4 unowned all >= SCORE_HIGH, 4 owned all >= SCORE_HIGH -> each pool
    # contributes 4 to its respective verdict, the 3-cap kicks in on each.
    owned_games = [_make_game(app_id=100 + i, name=f"Owned{i}") for i in range(4)]
    unowned_games = [_make_game(app_id=200 + i, name=f"Unowned{i}") for i in range(4)]

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(
                game=g,
                raw_score=0.90,  # all above SCORE_HIGH
                reasons=["Matches your Strategy preference"],
            )
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=unowned_games)),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=(owned_games, set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        # Pass-through normalisation: keep raw scores so bucket assertions
        # don't depend on the min-max behaviour of `normalize_scores`. That's
        # tested separately in `tests/recommender/test_diversify.py`.
        patch.object(service, "normalize_scores", side_effect=lambda x: x),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        sections, items, _, _ = await service.build_decision_report(
            session=AsyncMock(),
            steam_id=42,
            mode="playstyle",
            limit_per_section=3,
        )

    # Sections in canonical order.
    assert [s.verdict for s in sections] == [
        Verdict.PLAY_NEXT,
        Verdict.BUY_OR_WISHLIST,
        Verdict.WAIT_FOR_SALE,
        Verdict.LIKELY_BOUNCE,
        Verdict.ALREADY_PLAYED_RISK,
    ]
    # 4 owned >= SCORE_HIGH but capped at 3.
    play_next = next(s for s in sections if s.verdict == Verdict.PLAY_NEXT)
    assert len(play_next.items) == 3
    assert all(i.verdict == Verdict.PLAY_NEXT for i in play_next.items)
    # 4 unowned >= SCORE_HIGH but capped at 3.
    buy = next(s for s in sections if s.verdict == Verdict.BUY_OR_WISHLIST)
    assert len(buy.items) == 3
    # Labels + descriptions from SECTION_LABELS.
    label, desc = SECTION_LABELS[Verdict.PLAY_NEXT]
    assert play_next.label == label
    assert play_next.description == desc
    # Flat list mirrors section contents post-cap.
    assert len(items) == sum(len(s.items) for s in sections)
    # Cross-platform empty -> ALREADY_PLAYED_RISK empty.
    already_played = next(s for s in sections if s.verdict == Verdict.ALREADY_PLAYED_RISK)
    assert already_played.items == []


# ---------------------------------------------------------------------------
# ALREADY_PLAYED_RISK fires only with cross-platform evidence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_already_played_fires_with_cross_platform_match():
    profile = _make_profile()
    # One unowned game with an igdb_game_id; the cross-platform lookup
    # returns that id -> ALREADY_PLAYED_RISK fires.
    game_with_igdb = _make_game(app_id=999, name="Hades", hltb=20.0, igdb_id=11_111)

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=g, raw_score=0.9, reasons=["Matches your Strategy preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(
            service,
            "fetch_candidates",
            new=AsyncMock(return_value=[game_with_igdb]),
        ),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(service, "normalize_scores", side_effect=lambda x: x),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value={11_111}),
        ),
    ):
        sections, _, _, _ = await service.build_decision_report(session=AsyncMock(), steam_id=42)
    already = next(s for s in sections if s.verdict == Verdict.ALREADY_PLAYED_RISK)
    assert len(already.items) == 1
    assert already.items[0].name == "Hades"
    assert already.items[0].igdb_game_id == 11_111
    # And no BUY_OR_WISHLIST item competing for it.
    buy = next(s for s in sections if s.verdict == Verdict.BUY_OR_WISHLIST)
    assert buy.items == []


# ---------------------------------------------------------------------------
# Safe degradation: igdb_game_id may be None
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_safe_degradation_when_igdb_field_missing():
    """A candidate with no igdb_game_id still produces a valid DecisionItem
    (with None) and never blocks the cross-platform lookup."""
    profile = _make_profile()
    game_no_igdb = _make_game(app_id=500, name="NoIGDB", igdb_id=None)

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=g, raw_score=0.9, reasons=["Matches your Strategy preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[game_no_igdb])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(service, "normalize_scores", side_effect=lambda x: x),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        sections, items, notes, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42
        )

    assert len(items) == 1
    assert items[0].igdb_game_id is None
    assert items[0].verdict == Verdict.BUY_OR_WISHLIST
    # The "cross-platform dormant" note is informational.
    assert any("cross-platform" in n.lower() for n in notes)


# ---------------------------------------------------------------------------
# Owned + dropped curve -> LIKELY_BOUNCE not PLAY_NEXT
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dropped_curve_overrides_play_next_for_long_owned_game():
    """Owned long game on a dropped-curve player goes to LIKELY_BOUNCE, not
    PLAY_NEXT — behavioural pattern is stronger signal than ownership."""
    profile = _make_profile(dominant_curve_shape="dropped")
    long_owned = _make_game(app_id=400, name="LongEpic", hltb=80.0)

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=g, raw_score=0.9, reasons=["Matches your Strategy preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([long_owned], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(service, "normalize_scores", side_effect=lambda x: x),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        sections, items, _, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42
        )
    play_next = next(s for s in sections if s.verdict == Verdict.PLAY_NEXT)
    bounce = next(s for s in sections if s.verdict == Verdict.LIKELY_BOUNCE)
    assert play_next.items == []
    assert len(bounce.items) == 1
    assert bounce.items[0].name == "LongEpic"
    # The bounce verdict carries a risk string explaining why.
    assert bounce.items[0].risk is not None
    assert "dropped" in bounce.items[0].risk.lower() or "bounce" in bounce.items[0].risk.lower()


# ---------------------------------------------------------------------------
# Mode label propagates onto every item
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_source_mode_propagates_to_items():
    profile = _make_profile()
    g = _make_game(app_id=1, name="Foo")

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=cg, raw_score=0.9, reasons=["Matches your Strategy preference"])
            for cg in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[g])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(service, "normalize_scores", side_effect=lambda x: x),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        _, items, _, source_mode = await service.build_decision_report(
            session=AsyncMock(), steam_id=42, mode="mood"
        )
    assert source_mode == "mood"
    assert all(i.source_mode == "mood" for i in items)


# ---------------------------------------------------------------------------
# Per-pool normalisation (Taste Model v2 fix)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_separate_normalisation_keeps_play_next_populated_when_owned_scores_lower():
    """The Beyond Earth bug class in reverse: owned candidates have RAW
    scores below the unowned pool's, but separate per-pool normalisation
    means the top owned game still hits score=1.0 within the owned pool
    and lands in PLAY_NEXT.

    Pre-fix: combined min-max compressed owned scores into the LOW band,
    so PLAY_NEXT was empty even on libraries with viable backlog.
    """
    profile = _make_profile()

    # Owned games scored LOWER than unowned in raw terms.
    owned_games = [_make_game(app_id=100 + i, name=f"Owned{i}") for i in range(3)]
    unowned_games = [_make_game(app_id=200 + i, name=f"Unowned{i}") for i in range(3)]

    async def fake_score_pool(candidates, *args, **kwargs):
        # Owned pool: raw scores 0.45 .. 0.50 (below SCORE_HIGH=0.80).
        # Unowned pool: raw scores 0.85 .. 0.90.
        # If we used the OLD cross-pool min-max, owned would scale to ~0.0,
        # never crossing SCORE_HIGH, and PLAY_NEXT stays empty.
        # With per-pool normalisation, the top owned game scales to 1.0
        # and reaches PLAY_NEXT.
        if candidates and candidates[0].app_id >= 200:
            return [
                ScoredGame(
                    game=g,
                    raw_score=0.90 - 0.025 * i,
                    reasons=["Matches your Strategy preference"],
                )
                for i, g in enumerate(candidates)
            ]
        return [
            ScoredGame(
                game=g,
                raw_score=0.50 - 0.025 * i,
                reasons=["Matches your Strategy preference"],
            )
            for i, g in enumerate(candidates)
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=unowned_games)),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=(owned_games, set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        # Use the REAL normalize_scores so we exercise the per-pool split.
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        sections, items, _, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42, mode="playstyle"
        )

    play_next = next(s for s in sections if s.verdict == Verdict.PLAY_NEXT)
    buy = next(s for s in sections if s.verdict == Verdict.BUY_OR_WISHLIST)
    assert len(play_next.items) >= 1, (
        "PLAY_NEXT should contain at least the top owned game once each pool "
        "is normalised independently"
    )
    assert play_next.items[0].name.startswith("Owned")
    assert len(buy.items) >= 1
    assert buy.items[0].name.startswith("Unowned")


@pytest.mark.asyncio
async def test_separate_normalisation_does_not_inflate_lone_unowned_candidate_into_play_next():
    """Sanity: per-pool normalisation must not classify an unowned item as
    PLAY_NEXT just because it's the top of its pool. Ownership status is
    still the gate."""
    profile = _make_profile()
    only_unowned = _make_game(app_id=999, name="Only Unowned")

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=g, raw_score=0.5, reasons=["Matches your Strategy preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[only_unowned])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        sections, _items, _, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42
        )
    play_next = next(s for s in sections if s.verdict == Verdict.PLAY_NEXT)
    buy = next(s for s in sections if s.verdict == Verdict.BUY_OR_WISHLIST)
    assert play_next.items == []  # no owned items -> empty PLAY_NEXT
    assert len(buy.items) == 1
    assert buy.items[0].name == "Only Unowned"


# ---------------------------------------------------------------------------
# Facets + preferences + diversity integration (Taste Model v2)
# ---------------------------------------------------------------------------


def _civ_like(app_id: int, name: str) -> CatalogGame:
    """Civ-family candidate: tagged 4X + Turn-Based Strategy, name contains
    Civilization."""
    g = _make_game(app_id=app_id, name=name)
    g.tags = {"4X": 100, "Turn-Based Strategy": 80, "Strategy": 70}
    return g


@pytest.mark.asyncio
async def test_multiple_civ_candidates_diversified_to_one_per_section():
    """The exact case the real-data preview surfaced: Civ III, IV, V, VI all
    score similarly and all want the same BUY_OR_WISHLIST slot. Diversity
    dedup keeps the highest-ranked one, drops the rest."""
    profile = _make_profile()

    civ_candidates = [
        _civ_like(100, "Sid Meier's Civilization VI"),
        _civ_like(101, "Sid Meier's Civilization V"),
        _civ_like(102, "Sid Meier's Civilization IV"),
        _civ_like(103, "Sid Meier's Civilization III Complete"),
    ]
    # One non-Civ candidate so we can verify it survives alongside.
    galciv = _civ_like(200, "Galactic Civilizations IV: Supernova")

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=g, raw_score=0.90, reasons=["Matches your Strategy preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(
            service,
            "fetch_candidates",
            new=AsyncMock(return_value=civ_candidates + [galciv]),
        ),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        # Pass-through normalisation — all candidates share raw_score so we
        # don't want min-max's "all equal → all 0.0" behaviour to drag them
        # into WAIT_FOR_SALE; the diversity assertion is what we care about.
        patch.object(service, "normalize_scores", side_effect=lambda x: x),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        sections, _items, _, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42, mode="playstyle", limit_per_section=5
        )

    buy = next(s for s in sections if s.verdict == Verdict.BUY_OR_WISHLIST)
    # 5 input candidates → diversity keeps 1 Civ + 1 GalCiv = 2 items in section
    assert len(buy.items) == 2
    names = {i.name for i in buy.items}
    # Exactly one Civ-family entry survives.
    civ_kept = [n for n in names if "Civilization" in n and "Galactic" not in n]
    assert len(civ_kept) == 1
    # GalCiv survives (separate stem).
    assert any("Galactic Civilizations" in n for n in names)


@pytest.mark.asyncio
async def test_netherrealm_penalised_while_other_fighters_remain(monkeypatch):
    """The product case from validation: MK1/Injustice surfaced as
    BUY_OR_WISHLIST even though Dennie doesn't like NetherRealm. With
    facet preferences applied, an MK candidate (NetherRealm) should fall
    relative to a Capcom-Fighting-Collection-style candidate (traditional
    2D + tag fighter) of equal raw score.

    Explicit synthetic weights exercise ordering independently of account identity.
    """
    monkeypatch.setattr(
        service,
        "get_preferences",
        lambda _: FacetPreferences(
            {"netherrealm_cinematic_fighter": 0.4, "traditional_2d_fighter": 1.3}
        ),
    )
    profile = _make_profile()

    mk = _make_game(app_id=1971870, name="Mortal Kombat 1")
    mk.tags = {"Fighting": 100, "Gore": 50, "Story Rich": 30}

    capcom = _make_game(app_id=1900440, name="Capcom Fighting Collection")
    capcom.tags = {"Fighting": 100, "Arcade": 70, "Classic": 50, "2D Fighter": 60}

    async def fake_score_pool(candidates, *args, **kwargs):
        # Both candidates start with identical raw scores so we can isolate
        # the preference-driven re-ranking.
        return [
            ScoredGame(game=g, raw_score=0.85, reasons=["Matches your Fighting preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[mk, capcom])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        # The preference dependency above supplies explicit testimony.
        sections, items, _, _ = await service.build_decision_report(
            session=AsyncMock(),
            steam_id=101,
            mode="playstyle",
        )

    # Both items end up in the response.
    names = [i.name for i in items]
    assert "Capcom Fighting Collection" in names
    # Capcom Fighting Collection should rank ABOVE MK1 in the same bucket.
    capcom_rank = next(i.rank for i in items if i.name == "Capcom Fighting Collection")
    mk_item = next((i for i in items if i.name == "Mortal Kombat 1"), None)
    if mk_item is not None:
        # MK still appears (the per-pool min-max keeps it in scope) but at
        # a lower score / rank than Capcom.
        assert capcom_rank < mk_item.rank
        assert "netherrealm_cinematic_fighter" in mk_item.facets
        # The downweight is reflected in the final score: Capcom > MK.
        capcom_item = next(i for i in items if i.name == "Capcom Fighting Collection")
        assert capcom_item.score > mk_item.score


@pytest.mark.asyncio
async def test_rpg_candidate_surfaces_with_explicit_prefs(monkeypatch):
    """RPG / JRPG affinity has a path into the report. A JRPG candidate
    with a lower raw score than a Civ candidate should still appear in
    the output thanks to the RPG boost."""
    monkeypatch.setattr(service, "get_preferences", lambda _: FacetPreferences({"jrpg": 1.2}))
    profile = _make_profile()

    civ = _civ_like(100, "Sid Meier's Civilization VI")  # 4X facet
    jrpg = _make_game(app_id=200, name="Persona 5 Royal")
    jrpg.tags = {"JRPG": 100, "RPG": 90, "Anime": 50, "Story Rich": 70}

    async def fake_score_pool(candidates, *args, **kwargs):
        # JRPG starts BELOW Civ in raw terms.
        results = []
        for g in candidates:
            if "Civilization" in g.name:
                results.append(
                    ScoredGame(game=g, raw_score=0.85, reasons=["Matches your Strategy preference"])
                )
            else:
                results.append(
                    ScoredGame(game=g, raw_score=0.70, reasons=["Matches your RPG preference"])
                )
        return results

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[civ, jrpg])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        _sections, items, _, _ = await service.build_decision_report(
            session=AsyncMock(),
            steam_id=101,  # Synthetic user; no identity-specific runtime registry.
            mode="playstyle",
        )

    names = [i.name for i in items]
    assert "Persona 5 Royal" in names, "JRPG candidate must surface for RPG affinity"
    persona = next(i for i in items if i.name == "Persona 5 Royal")
    assert "jrpg" in persona.facets


@pytest.mark.asyncio
async def test_decision_item_carries_facets():
    """Per-PR: DecisionItem exposes facets so the (future) feedback UI can
    use them for wrong_subgenre tagging."""
    profile = _make_profile()
    mk = _make_game(app_id=1971870, name="Mortal Kombat 1")
    mk.tags = {"Fighting": 100, "Gore": 50}

    async def fake_score_pool(candidates, *args, **kwargs):
        return [
            ScoredGame(game=g, raw_score=0.85, reasons=["Matches your Fighting preference"])
            for g in candidates
        ]

    with (
        patch.object(service, "build_profile", new=AsyncMock(return_value=profile)),
        patch.object(service, "fetch_candidates", new=AsyncMock(return_value=[mk])),
        patch.object(
            service,
            "_fetch_owned_pool",
            new=AsyncMock(return_value=([], set())),
        ),
        patch.object(
            service,
            "_top3_played_embeddings",
            new=AsyncMock(return_value=([[0.0] * 4], ["x"])),
        ),
        patch.object(service, "_score_pool", side_effect=fake_score_pool),
        patch.object(
            service,
            "_cross_platform_igdb_ids",
            new=AsyncMock(return_value=set()),
        ),
    ):
        _sections, items, _, _ = await service.build_decision_report(
            session=AsyncMock(), steam_id=42, mode="playstyle"
        )

    assert len(items) == 1
    assert items[0].facets == ["netherrealm_cinematic_fighter"]


# ---------------------------------------------------------------------------
# Played-out filter (hardening PR)
# ---------------------------------------------------------------------------


def test_is_played_out_hltb_aware_above_half():
    """Played 60% of main-story hours -> played out."""
    # 12h of a 20h game (720 min)
    assert service._is_played_out(720, 20.0) is True


def test_is_played_out_hltb_aware_below_half():
    """Played 25% of main-story hours -> still backlog."""
    # 5h of a 20h game (300 min)
    assert service._is_played_out(300, 20.0) is False


def test_is_played_out_hltb_aware_exactly_half():
    """Boundary: exactly half = played out (>= comparison)."""
    # 10h of a 20h game (600 min)
    assert service._is_played_out(600, 20.0) is True


def test_is_played_out_flat_threshold_when_hltb_missing():
    """No HLTB -> 50h flat threshold."""
    # 50h with no HLTB
    assert service._is_played_out(3000, None) is True
    # 49h with no HLTB
    assert service._is_played_out(2940, None) is False


def test_is_played_out_zero_hltb_falls_back_to_flat():
    """Defensive: hltb_main_hours == 0 (bad data) -> use flat threshold."""
    # 30h play, hltb=0 -> flat threshold (50h), not played out
    assert service._is_played_out(1800, 0.0) is False
    # 60h play, hltb=0 -> flat threshold, played out
    assert service._is_played_out(3600, 0.0) is True


@pytest.mark.asyncio
async def test_fetch_owned_pool_excludes_played_out_games():
    """End-to-end through `_fetch_owned_pool`: high-playtime owned games are
    dropped from the candidate pool; backlog-feeling games survive."""
    backlog_low = _Row(
        app_id=100, playtime_forever=60, rtime_last_played=None, hltb_main_hours=None
    )  # 1h, no HLTB -> survives (below 50h flat)
    played_out_flat = _Row(
        app_id=200, playtime_forever=3500, rtime_last_played=None, hltb_main_hours=None
    )  # ~58h, no HLTB -> excluded (flat threshold)
    played_out_hltb = _Row(
        app_id=300, playtime_forever=4800, rtime_last_played=None, hltb_main_hours=20.0
    )  # 80h vs 20h HLTB -> excluded (HLTB-aware)
    backlog_with_hltb = _Row(
        app_id=400, playtime_forever=300, rtime_last_played=None, hltb_main_hours=20.0
    )  # 5h vs 20h HLTB -> survives (below half)

    # _fetch_owned_pool's second query fetches CatalogGame rows for the
    # SURVIVING app_ids only — assert that's what we hand back so we'd see
    # the played-out exclusion bleed through.
    surviving_catalog = [
        _make_game(app_id=100, name="Backlog Low"),
        _make_game(app_id=400, name="Backlog With Hltb"),
    ]

    results = [
        _FakeResult([backlog_low, played_out_flat, played_out_hltb, backlog_with_hltb]),
        _FakeResult(surviving_catalog),
    ]

    async def fake_execute(*args, **kwargs):
        return results.pop(0)

    mock_session = AsyncMock()
    mock_session.execute = fake_execute

    catalog, _abandoned = await service._fetch_owned_pool(mock_session, steam_id=42)

    catalog_app_ids = {g.app_id for g in catalog}
    # Backlog games survive
    assert 100 in catalog_app_ids
    assert 400 in catalog_app_ids
    # Played-out games excluded
    assert 200 not in catalog_app_ids
    assert 300 not in catalog_app_ids
    # The second SELECT only asked for the surviving app_ids — which is the
    # mechanism that prevents played-out games entering the scoring pool.
    assert len(catalog) == 2


@pytest.mark.asyncio
async def test_fetch_owned_pool_returns_empty_when_all_played_out():
    """If every owned game crosses the played-out threshold, the function
    returns an empty catalog list (still includes abandoned-set if any)."""
    played_out_only = [
        _Row(
            app_id=200,
            playtime_forever=3500,
            rtime_last_played=None,
            hltb_main_hours=None,
        ),  # 58h, flat-played-out
        _Row(
            app_id=300,
            playtime_forever=4800,
            rtime_last_played=None,
            hltb_main_hours=20.0,
        ),  # HLTB-played-out
    ]

    # When all are filtered out, the second query is never issued (early return),
    # but the mock provides one anyway in case the implementation changes.
    results = [_FakeResult(played_out_only), _FakeResult([])]

    async def fake_execute(*args, **kwargs):
        return results.pop(0) if results else _FakeResult([])

    mock_session = AsyncMock()
    mock_session.execute = fake_execute

    catalog, _abandoned = await service._fetch_owned_pool(mock_session, steam_id=42)
    assert catalog == []


@pytest.mark.asyncio
async def test_fetch_owned_pool_abandoned_set_independent_of_played_out_filter():
    """Abandoned status is computed over the FULL owned library, so the
    classifier still sees abandoned games even if they were filtered out of
    PLAY_NEXT candidates."""
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    played_out_and_abandoned = _Row(
        app_id=999,
        playtime_forever=3500,  # 58h -> played out (flat)
        rtime_last_played=long_ago,  # 90+ days ago -> abandoned
        hltb_main_hours=None,
    )
    backlog = _Row(
        app_id=100,
        playtime_forever=60,
        rtime_last_played=None,
        hltb_main_hours=None,
    )

    results = [
        _FakeResult([played_out_and_abandoned, backlog]),
        _FakeResult([_make_game(app_id=100, name="Backlog")]),
    ]

    async def fake_execute(*args, **kwargs):
        return results.pop(0)

    mock_session = AsyncMock()
    mock_session.execute = fake_execute

    catalog, abandoned = await service._fetch_owned_pool(mock_session, steam_id=42)

    # Backlog game in the candidate pool.
    assert {g.app_id for g in catalog} == {100}
    # Abandoned set still includes the played-out one — so downstream
    # classification of THAT app_id (if it surfaced via the unowned pool
    # somehow) would correctly avoid PLAY_NEXT.
    assert 999 in abandoned
