"""LLM Taste Narrative — call site.

Single public function `narrate()` takes a profile + a recommendation +
its explanation and returns 2-3 sentences of prose. Backwards-compatible
no-op when `ANTHROPIC_API_KEY` is unset — the route layer surfaces this
as a 503 so unconfigured deployments still boot cleanly.

Caching strategy (see `shared/prompt-caching.md`):

  render order:  system  →  messages
  cache boundary: `cache_control` on the last system block

  system = [
      persona + style guide,                    ← shared prefix
      profile JSON (trait summary, fingerprint),  ← shared prefix
      cache_control marker                      ← breakpoint
  ]
  messages = [
      user message with per-pick payload        ← outside cache
  ]

The profile rarely changes within one session (it's rebuilt fresh each
time but `taste_embedding` and the trait scalars are stable across the
hot path). Multiple narrate calls in a row hit the cache.

Anti-patterns avoided:
- No `datetime.now()` in the system prompt (would invalidate every request)
- Profile fields are serialised with sorted keys so byte order is stable
- The recommendation payload sits in the *user* message, not system —
  the cache_control breakpoint stays before it
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import anthropic

from hyperion.config import get_settings
from hyperion.profile.models import PlayerProfile

log = logging.getLogger(__name__)

_MODEL = "claude-opus-4-7"
_MAX_TOKENS = 400  # 2-3 sentences ≈ 60-100 tokens; generous ceiling.
_EFFORT = "low"

# Cached after first construction. The Anthropic SDK is thread-safe and
# manages its own connection pool; we don't need per-request clients.
_client: anthropic.AsyncAnthropic | None = None


class NarratorError(Exception):
    """Anything went wrong calling the narrator."""


class NarratorUnavailableError(NarratorError):
    """`ANTHROPIC_API_KEY` isn't set. Route layer maps this to 503."""


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is not None:
        return _client
    key = get_settings().anthropic_api_key.get_secret_value()
    if not key:
        raise NarratorUnavailableError(
            "ANTHROPIC_API_KEY is not configured; narrator is disabled."
        )
    _client = anthropic.AsyncAnthropic(api_key=key)
    return _client


def reset_client() -> None:
    """Clear cached client. Tests use this; production relies on process restart."""
    global _client
    _client = None


_PERSONA = """You are Hyperion's Taste Narrator.

You write 2-3 sentence prose explanations for why a game was recommended to a
specific player. You receive:
  - A player profile: scalar traits, genre fingerprint, behavioural patterns.
  - A candidate game with a structured score breakdown: trait contributions,
    score adjustments, optional neighbour references.

Your job is to translate the numbers into prose a real person would want to
read. The output should feel personal — never generic — and lean on the
strongest signals from the explanation rather than listing everything.

Style:
- Direct second person ("you"). No corporate hedging.
- Be specific. Cite the strongest trait contribution and one secondary signal.
- If an adjustment fired (genre mismatch, dropped-curve), acknowledge it
  honestly — these are interesting picks despite something.
- Avoid hype words ("amazing", "perfect", "love"). State the fit dryly.
- 2-3 sentences. Stop. Never bullet points, never markdown."""


def _build_system_prompt(profile: PlayerProfile) -> list[dict[str, Any]]:
    """Return the system message blocks with the profile baked in.

    Profile JSON uses `sort_keys=True` for byte stability — without it,
    Python dict iteration order would vary across processes and invalidate
    the cache silently.
    """
    profile_summary = {
        "completionist": round(profile.completionist, 3),
        "stickiness": round(profile.stickiness, 3),
        "recency_drift": round(profile.recency_drift, 3),
        "difficulty_seeker": round(profile.difficulty_seeker, 3),
        "session_profile": profile.session_profile,
        "genre_fingerprint": {
            k: round(v, 4) for k, v in profile.genre_fingerprint.items()
        },
        "inferred_median_session_hours": round(profile.inferred_median_session_hours, 2),
        "inferred_p90_session_hours": round(profile.inferred_p90_session_hours, 2),
        "binge_coefficient": round(profile.binge_coefficient, 3),
        "dominant_curve_shape": profile.dominant_curve_shape,
    }
    return [
        {"type": "text", "text": _PERSONA},
        {
            "type": "text",
            "text": "Player profile:\n" + json.dumps(profile_summary, sort_keys=True, indent=2),
            # Cache breakpoint lands here. Everything above (persona + profile)
            # is shared across calls in the same session.
            "cache_control": {"type": "ephemeral"},
        },
    ]


@dataclass(frozen=True)
class NarrateInput:
    """Per-call payload assembled by the route layer."""

    mode: str
    game_name: str
    score: float
    reasons: list[str]
    explanation: dict[str, Any]  # already-serialised Explanation.to_dict()


async def narrate(profile: PlayerProfile, payload: NarrateInput) -> str:
    """Produce 2-3 sentences of prose. Raises NarratorError on failure.

    The structured explanation goes into the user message as JSON — keeping
    it outside the cache breakpoint so per-pick changes don't invalidate
    the cached profile prefix.
    """
    client = _get_client()

    user_payload = {
        "mode": payload.mode,
        "game": payload.game_name,
        "match_score": round(payload.score, 3),
        "reasons": payload.reasons,
        "explanation": payload.explanation,
    }

    try:
        response = await client.messages.create(
            model=_MODEL,
            max_tokens=_MAX_TOKENS,
            output_config={"effort": _EFFORT},
            system=_build_system_prompt(profile),
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Write 2-3 sentences explaining why this candidate fits "
                        "the player above. Use the explanation's contributions "
                        "and any fired adjustments as your evidence.\n\n"
                        + json.dumps(user_payload, sort_keys=True, indent=2)
                    ),
                }
            ],
        )
    except anthropic.APIError as exc:
        log.warning(
            "narrator.api_error",
            extra={"status": getattr(exc, "status_code", None), "type": type(exc).__name__},
        )
        raise NarratorError(f"Anthropic API error: {exc}") from exc

    # Verify cache behaviour in dev — log once per call. If cache_read stays
    # zero across requests with the same profile, the system prompt has a
    # silent invalidator (most likely an unsorted dict).
    log.info(
        "narrator.usage",
        extra={
            "input_tokens": response.usage.input_tokens,
            "cache_creation_input_tokens": getattr(
                response.usage, "cache_creation_input_tokens", 0
            ),
            "cache_read_input_tokens": getattr(
                response.usage, "cache_read_input_tokens", 0
            ),
            "output_tokens": response.usage.output_tokens,
            "stop_reason": response.stop_reason,
        },
    )

    # Stitch together every text block. Adaptive thinking is off here so
    # the response is text-only in practice, but be defensive in case
    # max_tokens cuts mid-block.
    parts = [b.text for b in response.content if b.type == "text"]
    text = " ".join(p.strip() for p in parts).strip()
    if not text:
        raise NarratorError("Narrator returned empty response")
    return text
