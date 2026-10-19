"""Conservative public metadata for a curated set of PlayStation game titles.

Sources and edition limits are documented in docs/runbooks/playstation-metadata.md.
This registry contains no account data, catalog IDs, access claims or playtime estimates.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class PlaystationMetadata:
    name: str
    tags: tuple[str, ...]
    source_urls: tuple[str, ...]
    description: str = ""


# Tags are a conservative translation of primary-source genres/mechanics into the
# catalog vocabulary. Descriptions are short factual paraphrases, not copied blurbs.
_GAMES: tuple[PlaystationMetadata, ...] = (
    PlaystationMetadata(
        "Bloodborne",
        ("Action RPG", "RPG", "Souls-like", "Horror"),
        (
            "https://www.playstation.com/en-us/games/bloodborne/",
            "https://blog.playstation.com/2018/10/25/"
            "playstation-now-6-classic-horror-games-to-download-for-ps4/",
        ),
        "An action RPG about hunting creatures in the afflicted city of Yharnam, "
        "with weapon-based combat and explorable underground dungeons.",
    ),
    PlaystationMetadata(
        "The Last of Us Remastered",
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/the-last-of-us-remastered/",),
        "Joel and Ellie travel across a United States transformed by a pandemic in "
        "this remastered action adventure.",
    ),
    PlaystationMetadata(
        "Until Dawn",
        ("Adventure", "Horror", "Choices Matter"),
        ("https://store.playstation.com/en-us/product/UP9000-CUSA00359_00-UNTILDAWN0000001/",),
        "A branching horror adventure in which the player's decisions determine "
        "which characters survive.",
    ),
    PlaystationMetadata(
        "Uncharted: The Nathan Drake Collection",
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/uncharted/",),
        "A collection of the first three Uncharted single-player campaigns, "
        "following Nathan Drake's treasure-hunting adventures.",
    ),
    PlaystationMetadata(
        "FIFA 15",
        ("Sports", "Football (Soccer)"),
        (
            "https://news.ea.com/press-releases/press-releases-details/2014/"
            "EA-SPORTS-FIFA-15-Available-Now-in-North-America/default.aspx",
            "https://store.playstation.com/en-us/concept/220518",
        ),
        "EA Sports' football game recreates team matches with players reacting "
        "to their teammates and opponents as the match unfolds.",
    ),
    PlaystationMetadata(
        "FIFA 17",
        ("Sports", "Football (Soccer)"),
        (
            "https://news.ea.com/press-releases/press-releases-details/2016/"
            "Make-Your-Mark-in-EA-SPORTS-FIFA-17-Available-Now-Worldwide/default.aspx",
        ),
        "EA Sports' football game features team-based matches and the Alex Hunter "
        "story mode, The Journey, on PS4.",
    ),
    PlaystationMetadata(
        "The Last Guardian",
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/the-last-guardian/",),
        "A boy and a mysterious creature form a bond and rely on each other to "
        "escape dangerous ruins.",
    ),
    PlaystationMetadata(
        "Bound",
        ("Platformer", "3D Platformer"),
        ("https://blog.playstation.com/2015/12/03/bound-revealed-for-ps4/",),
        "A narrative-focused 3D platformer with a dancer protagonist and worlds "
        "inspired by modern art.",
    ),
    PlaystationMetadata(
        "Guilty Gear Xrd -Revelator-",
        ("Fighting", "2D Fighter", "Anime"),
        (
            "https://store.playstation.com/FR-fr/product/EP4293-CUSA04759_00-GGXRDREVEU000100",
            "https://www.arcsystemworks.com/guilty-gear-xrd-revelator-available-today-on-steam/",
        ),
        "A Guilty Gear fighting game combining 2D combat with cel-shaded 3D "
        "characters, anime-style animation and a story mode.",
    ),
    PlaystationMetadata(
        "Persona 5",
        ("RPG", "JRPG"),
        ("https://atlus.com/games/persona5/",),
        "A Japanese role-playing game about Tokyo high school students who lead "
        "double lives as the Phantom Thieves.",
    ),
    PlaystationMetadata(
        "Shadow of the Colossus",
        ("Action", "Adventure"),
        ("https://store.playstation.com/en-us/product/UP9000-CUSA08034_00-SOTC0000000000US",),
        "An adventure through ancient lands to seek towering colossi using a "
        "sword and bow in a quest to revive a loved one.",
    ),
    PlaystationMetadata(
        "UNDER NIGHT IN-BIRTH Exe:Late[st]",
        ("Fighting", "2D Fighter", "Arcade"),
        (
            "https://www.aksysgames.com/products/ps4-unist/",
            "https://store.playstation.com/en-us/product/UP1024-CUSA09405_00-UNIEXEST00000000",
        ),
        "A 2D fighting game with distinct character combat styles and a story "
        "set around the supernatural Hollow Night.",
    ),
    PlaystationMetadata(
        "The Last of Us Part II",
        ("Action", "Adventure", "Stealth"),
        ("https://www.playstation.com/en-us/games/the-last-of-us-part-ii/",),
        "Ellie's story continues in an action adventure featuring melee combat, "
        "crafting and stealth encounters.",
    ),
    PlaystationMetadata(
        "Marvel's Spider-Man",
        ("Action", "Adventure", "Open World"),
        ("https://blog.ja.playstation.com/2018/09/07/20180907-spiderman-2/",),
        "An open-world action adventure in which Peter Parker swings through "
        "Marvel's New York and fights crime as Spider-Man.",
    ),
    PlaystationMetadata(
        "Crash Team Racing Nitro-Fueled",
        ("Racing",),
        ("https://www.crashbandicoot.com/crashteamracing",),
        "A rebuilt Crash Team Racing kart racer with tracks, characters and "
        "customizable karts from across the series.",
    ),
    PlaystationMetadata(
        "Tekken 6",
        ("Fighting",),
        ("https://store.playstation.com/en-us/product/UP0700-PPSA07707_00-TEKKEN6000000000",),
        "A Tekken fighting game featuring character-based hand-to-hand combat "
        "and customizable fighters.",
    ),
    PlaystationMetadata(
        "ASTRO's PLAYROOM",
        ("Platformer", "Action"),
        ("https://store.playstation.com/en-us/product/IP9100-PPSA01325_00-PREINMASTER00000/",),
        "A platformer starring Astro, with worlds showcasing the DualSense "
        "controller and collectibles drawn from PlayStation history.",
    ),
    PlaystationMetadata(
        "Demon's Souls",
        ("Action RPG", "RPG", "Dark Fantasy"),
        (
            "https://direct.playstation.com/en-us/buy-games/demons-souls-ps5",
            "https://www.playstation.com/en-us/games/demons-souls/",
        ),
        "An action RPG set in the demon-ravaged kingdom of Boletaria, "
        "combining weapon combat, sorcery and the collection of souls.",
    ),
    PlaystationMetadata(
        "Grand Theft Auto V (PlayStation 5)",
        ("Action", "Adventure", "Open World"),
        ("https://www.playstation.com/en-us/games/grand-theft-auto-v/",),
        "The PlayStation 5 version of Grand Theft Auto V follows Franklin, "
        "Michael and Trevor through the open world of Los Santos and Blaine County.",
    ),
    PlaystationMetadata(
        "R4 Ridge Racer Type 4",
        ("Racing",),
        ("https://store.playstation.com/en-us/concept/10005099",),
        "The fourth Ridge Racer game centers on high-speed driving and a main "
        "mode following the life of a racer.",
    ),
    PlaystationMetadata(
        "Sword of the Sea",
        ("Adventure", "Exploration"),
        ("https://www.playstation.com/en-us/games/sword-of-the-sea/",),
        "A surfing adventure using a hoversword to traverse shifting landscapes "
        "and restore a lost ocean.",
    ),
    PlaystationMetadata(
        "Dragon Age: Inquisition",
        ("RPG", "Action RPG", "Open World", "Party-Based RPG"),
        ("https://www.ea.com/games/dragon-age/dragon-age-inquisition",),
        "A fantasy action RPG in which the Inquisitor leads a party of heroes "
        "through the regions of Thedas.",
    ),
    PlaystationMetadata(
        "Resident Evil Revelations 2",
        ("Horror", "Survival Horror"),
        ("https://www.playstation.com/en-us/games/resident-evil-revelations-2/",),
        "An episodic survival-horror game with interwoven stories, including "
        "Claire and Moira's attempt to escape an infested island.",
    ),
    PlaystationMetadata(
        "Red Dead Redemption 2",
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/red-dead-redemption-2/",),
        "An adventure set in 1899 America following Arthur Morgan and the "
        "Van der Linde gang as they flee lawmen and bounty hunters.",
    ),
    PlaystationMetadata(
        "GreedFall",
        ("RPG", "Adventure", "Action"),
        (
            "https://www.spiders-games.com/our-games/greedfall/",
            "https://www.focus-entmt.com/en/games/greedfall?lang=en",
        ),
        "A fantasy RPG on a remote island where quests can be approached "
        "through combat, diplomacy, deception or stealth.",
    ),
    PlaystationMetadata(
        "Guilty Gear -Strive-",
        ("Fighting", "2D Fighter", "Anime"),
        (
            "https://www.arcsystemworks.com/game/guilty-gear-strive/",
            "https://blog.playstation.com/?p=350455",
        ),
        "A 2D anime fighting game featuring the Guilty Gear cast, "
        "cel-shaded visuals and a voiced story mode.",
    ),
)


def _normalize_name(name: str) -> str:
    # Strip trademark symbols before NFKC, which would expand e.g. TM into letters.
    normalized = unicodedata.normalize("NFKC", name.translate(str.maketrans("", "", "™®℠")))
    return "".join(character for character in normalized.casefold() if character.isalnum())


# Platform/edition words are NEVER stripped globally: each accepted variation is
# explicit, so a PS5 remake, Royal, REV 2, DLC or individual collection member
# cannot accidentally inherit another game's metadata.
_ALIASES = {
    "EA Sports FIFA 15": "FIFA 15",
    "EA Sports FIFA 17": "FIFA 17",
    "Until Dawn 2015": "Until Dawn",
    "Until Dawn PS4": "Until Dawn",
    "Until Dawn PS4 original": "Until Dawn",
    "Shadow of the Colossus PS4": "Shadow of the Colossus",
    "Shadow of the Colossus 2018": "Shadow of the Colossus",
    "Demon's Souls PS5": "Demon's Souls",
    "Demon's Souls 2020": "Demon's Souls",
    "Marvel's Spider-Man PS4": "Marvel's Spider-Man",
    "Persona 5 original": "Persona 5",
    "Grand Theft Auto V PS5": "Grand Theft Auto V (PlayStation 5)",
    "R4 Ridge Racer Type 4 PS4 & PS5": "R4 Ridge Racer Type 4",
}
_METADATA_BY_NAME = {_normalize_name(metadata.name): metadata for metadata in _GAMES}
_METADATA_BY_NAME.update(
    (_normalize_name(alias), _METADATA_BY_NAME[_normalize_name(canonical)])
    for alias, canonical in _ALIASES.items()
)


def lookup_playstation_metadata(name: str) -> PlaystationMetadata | None:
    """Return public metadata for an exact normalized title, or None if unknown.

    A name-only match does not establish a provider ID, platform, ownership or
    edition when Sony uses the same unqualified name for multiple releases.
    """
    return _METADATA_BY_NAME.get(_normalize_name(name))


def is_known_playstation_game(name: str) -> bool:
    """Whether a title is a curated game, including known Sony unknown-category titles."""
    return lookup_playstation_metadata(name) is not None


__all__ = ["PlaystationMetadata", "lookup_playstation_metadata", "is_known_playstation_game"]
