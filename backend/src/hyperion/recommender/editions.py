"""Edition-insensitive title keys, so another edition of a played game is not "new".

Words are removed from the end only: one edition terminal ("Edition", "Remastered",
"Director's Cut", "Game of the Year"...) and then known qualifier words before it.
The first ordinary title word stops it, so numbers, subtitles and sequels survive.
"Anniversary" is deliberately not a terminal: "Fable Anniversary" and the new
"Fable" are different games.
"""

from hyperion.profile.connected import title_key

_TERMINALS = frozenset(
    {
        "edition",
        "remastered",
        "remaster",
        "cut",
        "goty",
        "definitive",
        "deluxe",
        "complete",
        "enhanced",
        "redux",
        "reloaded",
    }
)
_QUALIFIERS = frozenset(
    {
        "special",
        "definitive",
        "deathinitive",
        "complete",
        "deluxe",
        "ultimate",
        "gold",
        "platinum",
        "premium",
        "standard",
        "digital",
        "extended",
        "enhanced",
        "legendary",
        "royal",
        "collector's",
        "collectors",
        "director's",
        "directors",
        "goty",
        "hd",
        "windows",
        "pc",
        "steam",
        "spacer's",
        "choice",
        "game",
        "of",
        "the",
        "year",
        "-",
        "–",
        "—",
    }
)
_SEPARATORS = ":-–— "


def _norm(word: str) -> str:
    return word.casefold().replace("’", "'").strip(":,.!")


def edition_base_key(name: str) -> str:
    words = name.split()
    tokens = [_norm(w) for w in words]
    end = len(words)
    if end and (
        tokens[-1] in _TERMINALS or (tokens[-4:] == ["game", "of", "the", "year"] and end > 4)
    ):
        end -= 4 if tokens[-1] == "year" else 1
        while end > 1 and tokens[end - 1] in _QUALIFIERS:
            end -= 1
    stripped = " ".join(words[:end]).rstrip(_SEPARATORS)
    return title_key(stripped) or title_key(name)
