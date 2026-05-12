"""LLM Taste Narrative — turns a Recommendation + Explanation into prose.

Pro-tier surface per spec §5. Consumes the structured `Explanation` shape
that every scorer now populates (see `recommender/explanation.py`) plus the
caller's `PlayerProfile`. Returns 2-3 sentences a human would actually want
to read.

Architecture:

- **Client init is lazy.** `get_client()` constructs the Anthropic SDK on
  first call and caches it on module state. The backend boots fine without
  `ANTHROPIC_API_KEY` set — only callers actually invoking the narrator
  hit the missing-key path. Keeps tests and the catalog CLI from needing
  the key.

- **Prompt caching is the cost story.** The profile + persona + style
  guide go into the system prompt with a `cache_control: ephemeral`
  breakpoint on the last block. Repeated narrate calls in the same
  session (user clicks "Why this pick?" on several cards) share the
  cached prefix at ~0.1× input cost. The per-recommendation payload
  sits in the user message, outside the cache.

- **No thinking, low effort.** Narrations are 2-3 sentences — adaptive
  thinking would add 5-10s of latency for marginal quality gain. Effort
  `low` keeps the response terse and on-style.

- **Model: claude-opus-4-7.** Per Anthropic skill guidance — never
  downgrade to Sonnet without explicit user direction. Cost is real
  but Pro tier absorbs it; cost monitoring lives at the quota layer.
"""

from hyperion.narrator.caller import NarratorError, NarratorUnavailableError, narrate

__all__ = ["narrate", "NarratorError", "NarratorUnavailableError"]
