"""Pure facet multipliers. Persistent preferences live in hyperion.preferences."""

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


def get_preferences(steam_id: int) -> FacetPreferences:
    """Temporary neutral legacy adapter; ranking owners adopt the SQL service.

    Never reapply a process-local per-person seed: migration0011 already saved
    editable preferences once. Callers must use captured PreferencesOut values
    through the canonical ranking input to respect user edits and neutral resets.
    """
    return FacetPreferences()


__all__ = ["FacetPreferences", "get_preferences"]
