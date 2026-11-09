"""IGDB attribute names to the catalog's Steam tag vocabulary.

Static and hand-reviewed (spec 2026-11-08, section 5.3). Every target must exist in the
live catalog tag vocabulary; the command drops (and reports) any that does not, and a
unit test checks every target against a checked-in snapshot of the vocabulary. An IGDB
name mapped to nothing is simply absent from its table. Nothing is inferred beyond these
tables: a tag is always traceable to a named IGDB field on the cited record.

Matching an IGDB name is exact apart from letter case. Keywords map only when their folded
name (casefolded, spaces and hyphens removed) equals the folded name of a catalog tag.
Weights are not set here: every tag is uniform, as reviewed PlayStation tags are.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

IGDB_TAG_MAP_VERSION = "igdb-tags-v1"
MAX_KEYWORD_TAGS = 8

GENRES: Mapping[str, tuple[str, ...]] = {
    "Point-and-click": ("Point & Click", "Adventure"),
    "Fighting": ("Fighting",),
    "Shooter": ("Shooter",),
    "Music": ("Music", "Rhythm"),
    "Platform": ("Platformer",),
    "Puzzle": ("Puzzle",),
    "Racing": ("Racing",),
    "Real Time Strategy (RTS)": ("RTS", "Strategy"),
    "Role-playing (RPG)": ("RPG",),
    "Simulator": ("Simulation",),
    "Sport": ("Sports",),
    "Strategy": ("Strategy",),
    "Turn-based strategy (TBS)": ("Turn-Based Strategy", "Strategy"),
    "Tactical": ("Tactical",),
    "Hack and slash/Beat 'em up": ("Hack and Slash", "Beat 'em up"),
    "Quiz/Trivia": ("Trivia",),
    "Pinball": ("Pinball",),
    "Adventure": ("Adventure",),
    "Indie": ("Indie",),
    "Arcade": ("Arcade",),
    "Visual Novel": ("Visual Novel",),
    "Card & Board Game": ("Card Game", "Board Game"),
    "MOBA": ("MOBA",),
}

# "Non-fiction" maps to nothing and is deliberately absent.
THEMES: Mapping[str, tuple[str, ...]] = {
    "Action": ("Action",),
    "Fantasy": ("Fantasy",),
    "Science fiction": ("Sci-fi",),
    "Horror": ("Horror",),
    "Thriller": ("Thriller",),
    "Survival": ("Survival",),
    "Historical": ("Historical",),
    "Stealth": ("Stealth",),
    "Comedy": ("Comedy",),
    "Business": ("Economy",),
    "Drama": ("Drama",),
    "Sandbox": ("Sandbox",),
    "Educational": ("Education",),
    "Kids": ("Family Friendly",),
    "Open world": ("Open World",),
    "Warfare": ("War",),
    "Party": ("Party Game",),
    "4X (explore, expand, exploit, and exterminate)": ("4X",),
    "Erotic": ("Sexual Content",),
    "Mystery": ("Mystery",),
    "Romance": ("Romance",),
}

# "Auditory" maps to nothing and is deliberately absent.
PLAYER_PERSPECTIVES: Mapping[str, tuple[str, ...]] = {
    "First person": ("First-Person",),
    "Third person": ("Third Person",),
    "Bird view / Isometric": ("Isometric", "Top-Down"),
    "Side view": ("Side Scroller", "2D"),
    "Text": ("Text-Based",),
    "Virtual Reality": ("VR",),
}

GAME_MODES: Mapping[str, tuple[str, ...]] = {
    "Single player": ("Singleplayer",),
    "Multiplayer": ("Multiplayer",),
    "Co-operative": ("Co-op",),
    "Split screen": ("Split Screen", "Local Multiplayer"),
    "Massively Multiplayer Online (MMO)": ("Massively Multiplayer",),
    "Battle Royale": ("Battle Royale",),
}

_TABLES = (GENRES, THEMES, PLAYER_PERSPECTIVES, GAME_MODES)


def fold(value: str) -> str:
    """Casefold with spaces and hyphens removed: the keyword/tag equality key."""
    return "".join(c for c in value.casefold() if c not in " -")


def _casefolded(table: Mapping[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    return {name.casefold(): tags for name, tags in table.items()}


_LOOKUPS = tuple(_casefolded(table) for table in _TABLES)


def keyword_vocabulary(vocabulary: Iterable[str]) -> dict[str, str]:
    """Folded key to catalog spelling. When two catalog spellings fold alike (the live
    vocabulary has "Free to Play" and "Free To Play") the first in sorted order is kept,
    so the result never depends on iteration order."""
    folded: dict[str, str] = {}
    for tag in sorted(vocabulary):
        folded.setdefault(fold(tag), tag)
    return folded


def keyword_tags(keywords: Sequence[str], vocabulary: Mapping[str, str]) -> tuple[str, ...]:
    """At most MAX_KEYWORD_TAGS distinct catalog tags, in IGDB keyword order. A keyword
    maps only when its folded name equals a folded catalog tag; nothing else counts."""
    tags: list[str] = []
    for keyword in keywords:
        tag = vocabulary.get(fold(keyword))
        if tag is not None and tag not in tags:
            tags.append(tag)
            if len(tags) == MAX_KEYWORD_TAGS:
                break
    return tuple(tags)


def missing_targets(vocabulary: Iterable[str]) -> frozenset[str]:
    """Static map targets the supplied (live) vocabulary does not contain."""
    live = set(vocabulary)
    return frozenset(
        tag for table in _TABLES for tags in table.values() for tag in tags if tag not in live
    )


def map_attributes(
    *,
    genres: Sequence[str],
    themes: Sequence[str],
    player_perspectives: Sequence[str],
    game_modes: Sequence[str],
    keywords: Sequence[str],
    vocabulary: frozenset[str],
    keyword_vocab: Mapping[str, str] | None = None,
) -> tuple[str, ...]:
    """Deduped catalog tags in order genres, themes, perspectives, modes, keywords,
    dropping any target absent from ``vocabulary``. ``keyword_vocab`` is the folded keyword
    map for ``vocabulary`` (``keyword_vocabulary``); pass it when mapping many titles so it
    is built once instead of per call."""
    groups = (genres, themes, player_perspectives, game_modes)
    tags: list[str] = []
    for names, lookup in zip(groups, _LOOKUPS, strict=True):
        for name in names:
            for tag in lookup.get(name.casefold(), ()):
                if tag in vocabulary and tag not in tags:
                    tags.append(tag)
    if keyword_vocab is None:
        keyword_vocab = keyword_vocabulary(vocabulary)
    for tag in keyword_tags(keywords, keyword_vocab):
        if tag not in tags:
            tags.append(tag)
    return tuple(tags)
