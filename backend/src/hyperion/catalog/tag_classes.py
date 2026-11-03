"""Catalog tag classes shared by profile projection, retrieval and reasons.

Casefolded Steam tag names. These sets describe how a tag may be used, never whether a
game carries it: mode tags say how a game is played rather than what it is, and
descriptor tags describe reception, presentation, content rating or store meta.
"""

from __future__ import annotations

# How a game is played, not what it is. Excluded from genre alignment and from the
# interest anchors; a title with only these and no single-player tag is multiplayer-only.
MODE_TAGS = frozenset(
    {
        "singleplayer",
        "multi-player",
        "multiplayer",
        "co-op",
        "online co-op",
        "local co-op",
        "pvp",
        "online pvp",
        "local multiplayer",
        "competitive",
    }
)

# Reception, presentation, content-rating and store-meta tags. They are true shared
# properties and stay citable, but they say nothing about what a game is like to
# play, so they lead a reason only when no other shared property is supported.
DESCRIPTOR_TAGS = frozenset(
    {
        "1980's",
        "1990's",
        "2000's",
        "addictive",
        "atmospheric",
        "beautiful",
        "benchmark",
        "blood",
        "captions available",
        "cinematic",
        "classic",
        "colorful",
        "controller",
        "cult classic",
        "cute",
        "dark",
        "difficult",
        "e-sports",
        "early access",
        "emotional",
        "epic",
        "family friendly",
        "free to play",
        "funny",
        "gore",
        "great soundtrack",
        "indie",
        "linear",
        "masterpiece",
        "mature",
        "moddable",
        "nudity",
        "old school",
        "psychological",
        "relaxing",
        "remake",
        "remaster",
        "replay value",
        "retro",
        "sequel",
        "sexual content",
        "short",
        "soundtrack",
        "violent",
    }
)
