"""Per-user facet preferences — local overrides on top of the broad scorer.

The scorers rank candidates by embedding similarity + behavioural traits +
broad-tag overlap. That's good at coarse genre alignment ("plays a lot of
Fighting") and bad at sub-style discrimination ("plays Capcom Fighting
Collection but bounced off Mortal Kombat 1"). The facet layer in
`decision.facets` exposes the substyles; this module turns those facets
into per-user score multipliers.

Stage A scope: Dennie. The recommendation report flagged that broad
"Fighting" was surfacing NetherRealm titles (MK / Injustice) which he
specifically doesn't like, and that RPG / JRPG / action-RPG affinity had
no path into the output. The preferences below downweight NetherRealm
substyle, boost the fighting substyles his Steam history shows engagement
with (Capcom Fighting Collection, Marvel vs Capcom, Skullgirls), and
surface RPG facets so the report isn't strategy-and-fighting-only.

Multi-user productionisation is Stage B (persisted per-user prefs, a UI
to edit, perhaps learned from feedback). Today it's a hardcoded map keyed
by `steam_id`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Preferences data class
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FacetPreferences:
    """Per-user multiplicative weights applied to a candidate's score.

    A weight of 1.0 is the identity (no preference signal). Weights > 1.0
    boost the candidate; weights < 1.0 dampen. The applied multiplier for
    a candidate is the product of weights for each matched facet.

    Multiplicative chaining is intentional: a NetherRealm + 3D-fighter
    candidate gets BOTH penalties when both substyles are unloved. A
    JRPG + action-RPG candidate gets BOTH boosts.
    """

    facet_weights: dict[str, float] = field(default_factory=dict)

    def adjust_score(self, score: float, facets: list[str]) -> float:
        """Return `score` after applying preference weights from `facets`.

        Floor result at 0.0 (negative scores would invert downstream
        normalisation semantics). No upper clamp — strong positive
        preferences can push a candidate above 1.0 before normalisation,
        which is fine: per-pool min-max rescales the top of the pool to
        1.0 afterwards.
        """
        if not facets:
            return score
        multiplier = 1.0
        for f in facets:
            multiplier *= self.facet_weights.get(f, 1.0)
        return max(0.0, score * multiplier)

    def is_downweighted(self, facets: list[str]) -> bool:
        """True when at least one facet has a weight < 1.0. Used by the
        templating layer to surface the reason ('downweighted: NetherRealm')
        in card UI without exposing the weight value."""
        return any(self.facet_weights.get(f, 1.0) < 1.0 for f in facets)


# ---------------------------------------------------------------------------
# Dennie's hardcoded preferences — Stage A solo
# ---------------------------------------------------------------------------


# Local override informed by:
#  - Validation feedback: Mortal Kombat 1 / Injustice 2 surfaced as
#    BUY_OR_WISHLIST when user does NOT like NetherRealm fighters
#  - Steam library: Capcom Fighting Collection, Marvel vs Capcom Fighting
#    Collection, Street Fighter IV — traditional / tag / arcade substyles
#  - Mental model: "Civ + Fighters + Anime" — but Fighters means traditional
#    2D / tag / anime, not NetherRealm
#  - Stated complaint: RPG / JRPG / action-RPG affinity has no path into
#    the report despite owning multiple RPGs (Persona, Final Fantasy, etc.)
_DENNIE_FACET_WEIGHTS: dict[str, float] = {
    # Fighting — downweight NetherRealm hard, boost the substyles user
    # demonstrably plays.
    "netherrealm_cinematic_fighter": 0.4,
    "traditional_2d_fighter": 1.3,
    "anime_fighter": 1.3,
    "tag_fighter": 1.3,
    # Arena fighter is the licensed-IP space (Naruto Storm, Power Rangers).
    # Slight boost — user has shown interest historically, but it's not
    # core taste, so a softer multiplier than the traditional/tag/anime trio.
    "arena_fighter": 1.1,
    # RPG — give these a path into the report. The scorers don't naturally
    # surface RPG candidates because his playtime distribution is dominated
    # by Civ + Fighting; without a boost, RPG candidates can't compete in
    # the score band. These multipliers are moderate (1.2) — enough to make
    # an RPG candidate competitive, not enough to flood the report.
    "jrpg": 1.2,
    "action_rpg": 1.2,
    "open_world_rpg": 1.15,
    "party_based_rpg": 1.15,
    "tactical_rpg": 1.15,
}

DENNIE_PREFERENCES = FacetPreferences(facet_weights=_DENNIE_FACET_WEIGHTS)
DENNIE_STEAM_ID = 76561198000001001

# Empty fallback for users with no explicit prefs. Used by `get_preferences`
# when the steam_id is unknown — multiplicative identity, no effect on score.
_NEUTRAL = FacetPreferences()


# Registry keyed by steam_id. Stage A is single-user; Stage B grows this
# into a persisted per-user table.
_USER_PREFERENCES: dict[int, FacetPreferences] = {
    DENNIE_STEAM_ID: DENNIE_PREFERENCES,
}


def get_preferences(steam_id: int) -> FacetPreferences:
    """Return per-user preferences. Unknown users get the neutral identity.

    Pure function: no I/O. Stage A is hardcoded; the function signature
    matches what a Stage B DB-backed lookup will look like, so the call
    sites don't change when persistence lands.
    """
    return _USER_PREFERENCES.get(steam_id, _NEUTRAL)


__all__ = [
    "DENNIE_PREFERENCES",
    "DENNIE_STEAM_ID",
    "FacetPreferences",
    "get_preferences",
]
