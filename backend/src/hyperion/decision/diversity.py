"""Diversity caps for decision-report sections.

Real-user feedback flagged the report skewing heavily toward one franchise:
Civilization III, IV, Beyond Earth, Galactic Civilizations I all surfaced
in a single run despite there only being one "Civ-style 4X" decision a
user actually needs at a time.

This module provides:
  - `extract_franchise_stem(name)`  — deterministic stem extraction for
    grouping franchise variants (Civ III + Civ IV + Beyond Earth → one stem
    "civilization"; GalCiv I + GalCiv IV → one separate stem "galactic
    civilizations")
  - `dedupe_by_franchise(items, max_per_stem=1)` — keeps the highest-ranked
    item per stem, drops the rest

Pure functions. No DB, no I/O. Designed to be applied AFTER classification
+ section grouping and BEFORE per-section limits, so the cap actually bites
the bucket the user sees.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# Common subtitle separators in Steam game names.
_SUBTITLE_SEP = re.compile(r"\s*[:\-–—]\s*")

# Edition / re-release suffixes that aren't franchise-discriminating.
# Order matters: longer phrases first so partial matches don't eat the
# distinctive parts.
_EDITION_TOKENS = re.compile(
    r"\b("
    r"definitive edition|definitive|enhanced edition|enhanced|"
    r"ultimate edition|ultimate|complete edition|complete|"
    r"deluxe edition|deluxe|gold edition|gold|special edition|special|"
    r"anniversary edition|anniversary|remastered|hd|"
    r"game of the year|goty|"
    r"edition"
    r")\b",
    flags=re.IGNORECASE,
)

# Publisher prefixes — "Sid Meier's", "Tom Clancy's", "Disney's", etc.
# These are franchise-attribution, not series-distinctive. Stripping lets
# "Sid Meier's Civilization VI" and "Civilization VI" stem to the same key.
_PUBLISHER_PREFIX = re.compile(
    r"^("
    r"sid meier'?s|sid meier's|"
    r"tom clancy'?s|"
    r"disney'?s|disneys|"
    r"american mcgee'?s|"
    r"warren spector'?s|"
    r"will wright'?s"
    r")\s+",
    flags=re.IGNORECASE,
)

# Roman numerals + Arabic numerals (year-style 2024 numbers excluded by
# bounding to 1-3 digit Arabic and reasonable Roman). The intent is to
# strip sequence indicators ("III", "IV", "6") not release-year metadata.
_SEQUENCE_TOKEN = re.compile(
    r"\b("
    r"[ivxlcdm]{1,5}|"        # Roman numerals — up to MMMMM
    r"\d{1,3}"                # Arabic — up to 999 (avoids 2024 years)
    r")\b",
    flags=re.IGNORECASE,
)

# Whitespace collapse + non-alphanumeric strip for the final key.
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def extract_franchise_stem(name: str) -> str:
    """Reduce a game title to a franchise-grouping key.

    Examples:
      "Sid Meier's Civilization IV"                 -> "civilization"
      "Sid Meier's Civilization VI: Gathering Storm" -> "civilization"
      "Sid Meier's Civilization: Beyond Earth"      -> "civilization"
      "Galactic Civilizations IV: Supernova"        -> "galactic civilizations"
      "Mortal Kombat 11 Ultimate"                   -> "mortal kombat"
      "Street Fighter 6"                            -> "street fighter"

    Empty stem ("" — title was all sequence indicators / publisher prefix)
    is treated as "no franchise" by callers (each item gets a unique stem,
    so dedup has nothing to collapse).
    """
    if not name:
        return ""

    s = name.strip()

    # 1. Cut everything after the first subtitle separator (": Whatever",
    #    " - Whatever"). For franchise grouping we only care about the
    #    base name. "Civilization: Beyond Earth" -> "Civilization".
    s = _SUBTITLE_SEP.split(s, maxsplit=1)[0]

    # 2. Strip publisher prefix.
    s = _PUBLISHER_PREFIX.sub("", s)

    # 3. Strip edition tokens.
    s = _EDITION_TOKENS.sub("", s)

    # 4. Strip sequence indicators (Roman + Arabic numerals).
    s = _SEQUENCE_TOKEN.sub("", s)

    # 5. Lowercase + collapse non-alphanumeric runs to single spaces.
    s = s.lower().strip()
    s = _NON_ALNUM.sub(" ", s).strip()

    return s


def dedupe_by_franchise[T](
    items: Iterable[T],
    *,
    max_per_stem: int = 1,
    name_attr: str = "name",
) -> list[T]:
    """Keep at most `max_per_stem` items per franchise stem; preserve order.

    Items are processed in input order — the FIRST occurrence of each stem
    survives (so callers should sort by desirability before calling). Items
    whose name yields an empty stem are passed through unchanged.

    Generic over anything exposing the `.name` attribute (DecisionItem, but
    also test stand-ins). Module deliberately avoids importing DecisionItem
    to stay zero-dependency below `decision/`.
    """
    if max_per_stem < 1:
        raise ValueError("max_per_stem must be >= 1")

    seen: dict[str, int] = {}
    out: list[T] = []
    for item in items:
        name = getattr(item, name_attr, "")
        stem = extract_franchise_stem(name)
        if not stem:
            # Empty stem — can't group; pass through.
            out.append(item)
            continue
        count = seen.get(stem, 0)
        if count < max_per_stem:
            out.append(item)
            seen[stem] = count + 1
    return out


__all__ = ["dedupe_by_franchise", "extract_franchise_stem"]
