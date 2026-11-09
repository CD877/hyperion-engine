"""Source-reviewed PlayStation discovery data, independent of anyone's history.

Internal catalog IDs are not Sony/Steam provider IDs. Platforms describe native
releases, not backwards compatibility, ownership, purchasability or exclusivity.
See docs/runbooks/playstation-catalog.md for evidence and edition boundaries.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from hyperion.profile.playstation_metadata import lookup_playstation_metadata


@dataclass(frozen=True)
class PlaystationCatalogEntry:
    catalog_id: str
    name: str
    platforms: tuple[str, ...]
    tags: tuple[str, ...]
    source_urls: tuple[str, ...]
    description: str = ""
    release_year: int | None = None
    aliases: tuple[str, ...] = ()
    steam_names: tuple[str, ...] = ()
    cover_url: str | None = None


def _existing(
    slug: str,
    name: str,
    platforms: tuple[str, ...] = ("PS4",),
    *,
    destination: str | None = None,
    aliases: tuple[str, ...] = (),
    steam_names: tuple[str, ...] = (),
    additional_sources: tuple[str, ...] = (),
) -> PlaystationCatalogEntry:
    metadata = lookup_playstation_metadata(name)
    if metadata is None:
        raise ValueError(f"Missing reviewed PlayStation metadata: {name}")
    sources = (*metadata.source_urls, *additional_sources)
    if destination is not None:
        sources = (destination, *(url for url in sources if url != destination))
    return PlaystationCatalogEntry(
        catalog_id=f"playstation:{slug}",
        name=metadata.name,
        platforms=platforms,
        tags=metadata.tags,
        source_urls=sources,
        description=metadata.description,
        aliases=aliases,
        steam_names=steam_names,
    )


# Explicit internal slugs remain stable if a display name or destination changes.
# These 26 entries reuse the independently reviewed history metadata verbatim.
_EXISTING: tuple[PlaystationCatalogEntry, ...] = (
    _existing("bloodborne", "Bloodborne"),
    _existing("the-last-of-us-remastered", "The Last of Us Remastered"),
    _existing(
        "until-dawn-2015",
        "Until Dawn",
        aliases=("Until Dawn 2015", "Until Dawn PS4", "Until Dawn PS4 original"),
    ),
    _existing(
        "uncharted-the-nathan-drake-collection",
        "Uncharted: The Nathan Drake Collection",
        destination=(
            "https://store.playstation.com/en-us/product/UP9000-CUSA02320_00-UNCHARTEDTRILOGY/"
        ),
    ),
    _existing(
        "fifa-15",
        "FIFA 15",
        destination="https://store.playstation.com/en-us/concept/220518",
        aliases=("EA Sports FIFA 15",),
    ),
    _existing(
        "fifa-17",
        "FIFA 17",
        destination="https://store.playstation.com/en-us/concept/201407",
        aliases=("EA Sports FIFA 17",),
    ),
    _existing("the-last-guardian", "The Last Guardian"),
    _existing("bound", "Bound", destination="https://store.playstation.com/en-us/concept/214367"),
    _existing(
        "guilty-gear-xrd-revelator",
        "Guilty Gear Xrd -Revelator-",
        steam_names=("GUILTY GEAR Xrd -REVELATOR-",),
    ),
    _existing(
        "persona-5",
        "Persona 5",
        destination="https://store.playstation.com/en-us/product/UP2611-CUSA05877_00-PERSONA512345678",
        aliases=("Persona 5 original",),
    ),
    _existing(
        "shadow-of-the-colossus-2018",
        "Shadow of the Colossus",
        aliases=("Shadow of the Colossus PS4", "Shadow of the Colossus 2018"),
    ),
    _existing(
        "under-night-in-birth-exe-latest",
        "UNDER NIGHT IN-BIRTH Exe:Late[st]",
        destination="https://store.playstation.com/en-us/product/UP1024-CUSA09405_00-UNIEXEST00000000",
    ),
    _existing("the-last-of-us-part-ii", "The Last of Us Part II"),
    _existing(
        "marvels-spider-man-ps4",
        "Marvel's Spider-Man",
        aliases=("Marvel's Spider-Man PS4",),
        destination="https://www.playstation.com/en-gb/games/marvels-spider-man/",
        additional_sources=(
            "https://blog.playstation.com/2018/09/07/marvels-spider-man-swings-into-stores/",
        ),
    ),
    _existing(
        "crash-team-racing-nitro-fueled",
        "Crash Team Racing Nitro-Fueled",
        destination="https://www.playstation.com/en-gb/games/crash-team-racing-nitro-fueled/",
    ),
    _existing("tekken-6", "Tekken 6", ("PS4", "PS5")),
    _existing("astros-playroom", "ASTRO's PLAYROOM", ("PS5",)),
    _existing(
        "demons-souls-2020",
        "Demon's Souls",
        ("PS5",),
        destination="https://www.playstation.com/en-us/games/demons-souls/",
        aliases=("Demon's Souls PS5", "Demon's Souls 2020"),
    ),
    _existing(
        "grand-theft-auto-v-ps5",
        "Grand Theft Auto V (PlayStation 5)",
        ("PS5",),
        aliases=("Grand Theft Auto V PS5",),
    ),
    _existing(
        "r4-ridge-racer-type-4",
        "R4 Ridge Racer Type 4",
        ("PS4", "PS5"),
        aliases=("R4 Ridge Racer Type 4 PS4 & PS5",),
    ),
    _existing(
        "sword-of-the-sea",
        "Sword of the Sea",
        ("PS5",),
        steam_names=("Sword of the Sea",),
        additional_sources=("https://store.steampowered.com/app/2453160/",),
    ),
    _existing(
        "dragon-age-inquisition",
        "Dragon Age: Inquisition",
        destination="https://store.playstation.com/en-gb/product/EP0006-CUSA00503_00-DAINQUISITION000",
        additional_sources=(
            "https://blog.playstation.com/2014/11/16/the-drop-new-playstation-games-for-11182014/",
        ),
    ),
    _existing(
        "resident-evil-revelations-2",
        "Resident Evil Revelations 2",
        steam_names=("Resident Evil Revelations 2",),
        additional_sources=("https://store.steampowered.com/app/287290/",),
    ),
    _existing(
        "red-dead-redemption-2",
        "Red Dead Redemption 2",
        steam_names=("Red Dead Redemption 2",),
        additional_sources=("https://store.rockstargames.com/game/buy-red-dead-redemption-2",),
    ),
    _existing(
        "greedfall",
        "GreedFall",
        ("PS4", "PS5"),
        destination="https://www.playstation.com/en-us/games/greedfall/",
        steam_names=("GreedFall",),
        additional_sources=(
            "https://www.spiders-games.com/our-games/greedfall/",
            "https://store.steampowered.com/app/606880/",
        ),
    ),
    _existing(
        "guilty-gear-strive",
        "Guilty Gear -Strive-",
        ("PS4", "PS5"),
        destination="https://store.playstation.com/en-us/product/UP0036-PPSA02181_00-GGSTPS5US0000100/",
        steam_names=("GUILTY GEAR -STRIVE-",),
    ),
)


# New discovery candidates are intentionally independent of observed history.
_DISCOVERY: tuple[PlaystationCatalogEntry, ...] = (
    PlaystationCatalogEntry(
        "playstation:astro-bot",
        "ASTRO BOT",
        ("PS5",),
        ("Action", "Platformer", "3D Platformer"),
        ("https://www.playstation.com/en-us/games/astro-bot/",),
        "Astro travels between planets, uses new abilities and rescues scattered bots "
        "in a 3D platforming adventure.",
        2024,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202406/0500/8f15268257b878597757fcc5f2c9545840867bc71fc863b1.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:gran-turismo-7",
        "Gran Turismo 7",
        ("PS4", "PS5"),
        ("Racing", "Simulation"),
        ("https://www.playstation.com/en-us/games/gran-turismo-7/",),
        "A driving simulator centered on collecting, tuning and racing cars, with "
        "campaign events and driving lessons.",
        2022,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202511/0707/303f5701426596a09891f9f33fa93e49ae522d5295b26dce.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:dreams",
        "Dreams",
        ("PS4",),
        ("Action", "Adventure", "Sandbox"),
        ("https://www.playstation.com/en-us/games/dreams/",),
        "A creative game with tools for building games, art and music, community-made "
        "experiences and Media Molecule's Art's Dream story.",
        2020,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/2913/NE6EsohLBmlXJmgxaIGHVjh9.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:infamous-second-son",
        "inFAMOUS Second Son",
        ("PS4",),
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/infamous-second-son/",),
        "Delsin Rowe uses superhuman abilities in Seattle, choosing how to wield his "
        "powers while confronting the Department of Unified Protection.",
        2014,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/2122/LbSCli0LHy5Ou5yRfts6X7UB.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:infamous-first-light",
        "inFAMOUS First Light",
        ("PS4",),
        ("Action",),
        ("https://store.playstation.com/en-us/concept/202140",),
        "Fetch confronts her memories of Seattle and learns to harness her neon "
        "powers during imprisonment.",
        2014,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/2621/M0CI9BsnovDoicpZuHSe6888.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:gravity-rush-remastered",
        "Gravity Rush Remastered",
        ("PS4",),
        ("Action", "Adventure"),
        ("https://store.playstation.com/en-us/concept/226357/",),
        "Kat manipulates gravity to explore the floating city of Hekseville and "
        "protect its inhabitants in this remaster of her first adventure.",
        2016,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/2621/0kZ5nBLVvUg1RWMH5kvbaeM6.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:gravity-rush-2",
        "Gravity Rush 2",
        ("PS4",),
        ("Action", "Adventure", "Open World"),
        ("https://www.playstation.com/en-us/games/gravity-rush-2/",),
        "Kat and Raven confront a new threat as gravity manipulation opens up a "
        "floating city and three different combat styles.",
        2017,
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/2320/UQRzoZKzI3PjOYfPa2XOqS19.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:ratchet-and-clank-2016",
        "Ratchet & Clank (2016)",
        ("PS4",),
        ("Action", "Adventure", "Shooter"),
        ("https://www.playstation.com/en-us/games/ratchet-and-clank/",),
        "Ratchet and Clank's origin adventure is retold with new planets, weapons, "
        "bosses and sequences drawing on the 2016 film.",
        2016,
        aliases=("Ratchet & Clank PS4", "Ratchet and Clank 2016"),
        cover_url=(
            "https://image.api.playstation.com/"
            "cdn/UP9000/CUSA01047_00/XUMI7tohtY97NG57Aj6UAvrYKxFA9e2C.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:sackboy-a-big-adventure",
        "Sackboy: A Big Adventure",
        ("PS4", "PS5"),
        ("Platformer", "3D Platformer", "Action", "Co-op"),
        (
            "https://www.playstation.com/en-us/games/sackboy-a-big-adventure/",
            "https://www.playstation.com/en-us/games/sackboy-a-big-adventure/pc/",
        ),
        "Sackboy explores Craftworld in a 3D platforming adventure with solo and "
        "cooperative stages.",
        2020,
        steam_names=("Sackboy: A Big Adventure",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/1614/TJiBEQMJ9qa93lWBu4sKScY9.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:tearaway-unfolded",
        "Tearaway Unfolded",
        ("PS4",),
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/tearaway-unfolded/",),
        "Guide a paper messenger on a delivery through a world transformed by "
        "gusts of wind, light and objects passed through the screen.",
        2015,
    ),
    PlaystationCatalogEntry(
        "playstation:wipeout-omega-collection",
        "WipEout Omega Collection",
        ("PS4",),
        ("Racing",),
        ("https://www.playstation.com/en-us/games/wipeout-omega-collection/",),
        "A futuristic racing collection bringing together WipEout HD, HD Fury "
        "and 2048 with enhanced visuals.",
        2017,
    ),
    PlaystationCatalogEntry(
        "playstation:concrete-genie",
        "Concrete Genie",
        ("PS4",),
        ("Action", "Adventure", "Puzzle"),
        ("https://www.playstation.com/en-us/games/concrete-genie/",),
        "Ash uses a magical paintbrush to restore the town of Denska and creates "
        "living genies whose powers help solve puzzles.",
        2019,
    ),
    PlaystationCatalogEntry(
        "playstation:medievil-2019",
        "MediEvil (2019)",
        ("PS4",),
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/medievil/",),
        "The undead knight Sir Daniel Fortesque battles Zarok's forces through "
        "Gallowmere in a remake of the original action adventure.",
        2019,
        aliases=("MediEvil PS4",),
    ),
    PlaystationCatalogEntry(
        "playstation:killzone-shadow-fall",
        "Killzone Shadow Fall",
        ("PS4",),
        ("Action", "Shooter", "FPS", "Sci-fi"),
        ("https://store.playstation.com/en-us/product/UP9000-CUSA00190_00-KZ4RELEASE000041",),
        "A futuristic first-person shooter following a Shadow Marshal in a city "
        "divided between the Vektans and Helghast.",
        release_year=2013,
    ),
    PlaystationCatalogEntry(
        "playstation:the-order-1886",
        "The Order: 1886",
        ("PS4",),
        ("Action", "Adventure", "Shooter", "Third-Person Shooter"),
        ("https://store.playstation.com/en-us/product/UP9000-CUSA00785_00-TO1886GAME000000",),
        "Galahad and an order of knights use advanced weapons against an ancient "
        "foe in an alternative Victorian London.",
        2015,
    ),
    PlaystationCatalogEntry(
        "playstation:knack-2",
        "Knack 2",
        ("PS4",),
        ("Action", "Adventure", "Puzzle", "Co-op"),
        ("https://www.playstation.com/en-us/games/knack-2/",),
        "Knack changes size, gathers relics and battles revived ancient weapons "
        "in an adventure with puzzles and cooperative play.",
        2017,
    ),
    PlaystationCatalogEntry(
        "playstation:returnal",
        "Returnal",
        ("PS5",),
        ("Action", "Shooter", "Roguelike", "Sci-fi"),
        (
            "https://www.playstation.com/en-us/games/returnal/",
            "https://www.playstation.com/en-us/games/returnal/pc/",
        ),
        "Selene fights through changing alien environments and repeated deaths "
        "as she searches for a way out of a time loop.",
        2021,
        steam_names=("Returnal",),
    ),
    PlaystationCatalogEntry(
        "playstation:ratchet-and-clank-rift-apart",
        "Ratchet & Clank: Rift Apart",
        ("PS5",),
        ("Action", "Adventure", "Shooter"),
        ("https://www.playstation.com/en-us/games/ratchet-and-clank-rift-apart/",),
        "Ratchet, Clank and Rivet travel between dimensions and use an arsenal "
        "of unusual weapons against a robotic emperor.",
        steam_names=("Ratchet & Clank: Rift Apart",),
    ),
    PlaystationCatalogEntry(
        "playstation:god-of-war-2018",
        "God of War (2018)",
        ("PS4",),
        ("Action", "Adventure"),
        (
            "https://www.playstation.com/en-us/games/god-of-war/",
            "https://www.playstation.com/en-us/games/god-of-war/pc/",
        ),
        "Kratos and his son Atreus journey through the Norse wilds, confronting "
        "monsters and gods with close-quarters combat.",
        2018,
        aliases=("God of War PS4",),
        steam_names=("God of War",),
    ),
    PlaystationCatalogEntry(
        "playstation:god-of-war-ragnarok",
        "God of War Ragnarök",
        ("PS4", "PS5"),
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/god-of-war-ragnarok/",),
        "Kratos and Atreus journey across the Nine Realms, seeking answers and "
        "battling gods and monsters as Ragnarök approaches.",
        2022,
        aliases=("God of War Ragnarok",),
        steam_names=("God of War Ragnarök", "God of War Ragnarok"),
    ),
    PlaystationCatalogEntry(
        "playstation:horizon-zero-dawn-remastered",
        "Horizon Zero Dawn Remastered",
        ("PS5",),
        ("RPG", "Action RPG", "Adventure"),
        ("https://www.playstation.com/en-us/games/horizon-zero-dawn/",),
        "Aloy hunts machines and investigates her origins in a far-future Earth "
        "in this remastered action RPG.",
        2024,
        steam_names=("Horizon Zero Dawn Remastered",),
    ),
    PlaystationCatalogEntry(
        "playstation:horizon-forbidden-west",
        "Horizon Forbidden West",
        ("PS4", "PS5"),
        ("RPG", "Action RPG", "Adventure", "Open World"),
        ("https://www.playstation.com/en-us/games/horizon-forbidden-west/",),
        "Aloy explores a machine-filled frontier, encounters new tribes and "
        "seeks the source of a blight threatening life on Earth.",
    ),
    PlaystationCatalogEntry(
        "playstation:ghost-of-tsushima-directors-cut",
        "Ghost of Tsushima Director's Cut",
        ("PS4", "PS5"),
        ("Action", "Adventure", "Open World"),
        (
            "https://www.playstation.com/en-us/games/ghost-of-tsushima/",
            "https://www.playstation.com/en-us/games/ghost-of-tsushima/pc/",
        ),
        "Jin Sakai fights to defend Tsushima in an open-world samurai adventure, "
        "with the Iki Island expansion included in this edition.",
        steam_names=("Ghost of Tsushima DIRECTOR'S CUT",),
    ),
    PlaystationCatalogEntry(
        "playstation:ghost-of-yotei",
        "Ghost of Yōtei",
        ("PS5",),
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/ghost-of-yotei/",),
        "Atsu travels through 1600s northern Japan, developing her combat skills "
        "while seeking the outlaws responsible for her family's deaths.",
        aliases=("Ghost of Yotei",),
    ),
    PlaystationCatalogEntry(
        "playstation:death-stranding-2-on-the-beach",
        "Death Stranding 2: On the Beach",
        ("PS5",),
        ("Action", "Adventure", "Open World", "Exploration"),
        ("https://www.playstation.com/en-us/games/death-stranding-2-on-the-beach/",),
        "Sam transports cargo across a dangerous world, traveling on foot and "
        "by vehicle while confronting human and otherworldly enemies.",
        2025,
    ),
    PlaystationCatalogEntry(
        "playstation:stellar-blade",
        "Stellar Blade",
        ("PS5",),
        ("Action", "Adventure", "Sci-fi"),
        (
            "https://www.playstation.com/en-us/games/stellar-blade/",
            "https://www.playstation.com/en-us/games/stellar-blade/pc/",
        ),
        "Eve battles the Naytiba on a ruined Earth in a story-driven action "
        "adventure about humanity's future.",
        steam_names=("Stellar Blade",),
    ),
    PlaystationCatalogEntry(
        "playstation:the-last-of-us-part-i",
        "The Last of Us Part I",
        ("PS5",),
        ("Action", "Adventure", "Stealth"),
        (
            "https://www.playstation.com/en-us/games/the-last-of-us-part-i/",
            "https://www.playstation.com/en-us/games/the-last-of-us-part-i/pc/",
        ),
        "Joel and Ellie cross a pandemic-ravaged United States in a rebuilt "
        "version of the original survival adventure.",
        steam_names=("The Last of Us Part I",),
    ),
    PlaystationCatalogEntry(
        "playstation:the-last-of-us-part-ii-remastered",
        "The Last of Us Part II Remastered",
        ("PS5",),
        ("Action", "Adventure", "Stealth"),
        (
            "https://www.playstation.com/en-us/games/the-last-of-us-part-ii-remastered/",
            "https://blog.playstation.com/2024/12/12/the-last-of-us-part-ii-remastered-comes-to-pc-april-3-2025/",
        ),
        "Ellie and Abby's journeys return in a remastered action adventure "
        "with the additional No Return survival mode.",
        2024,
        steam_names=("The Last of Us Part II Remastered",),
    ),
    PlaystationCatalogEntry(
        "playstation:uncharted-legacy-of-thieves-collection",
        "Uncharted: Legacy of Thieves Collection",
        ("PS5",),
        ("Action", "Adventure"),
        ("https://www.playstation.com/en-us/games/uncharted-legacy-of-thieves-collection/",),
        "A collection of the remastered single-player campaigns of Uncharted 4 "
        "and The Lost Legacy, following Nathan Drake and Chloe Frazer.",
        2022,
        steam_names=("UNCHARTED: Legacy of Thieves Collection",),
    ),
    PlaystationCatalogEntry(
        "playstation:marvels-spider-man-miles-morales",
        "Marvel's Spider-Man: Miles Morales",
        ("PS4", "PS5"),
        ("Action", "Adventure", "Open World"),
        (
            "https://www.playstation.com/en-us/games/marvels-spider-man-miles-morales/",
            "https://www.playstation.com/en-us/games/marvels-spider-man-miles-morales/pc/",
        ),
        "Miles Morales learns to use his own Spider-Man powers while defending "
        "his new home in Marvel's New York.",
        2020,
        steam_names=("Marvel's Spider-Man: Miles Morales",),
    ),
    PlaystationCatalogEntry(
        "playstation:marvels-spider-man-2",
        "Marvel's Spider-Man 2",
        ("PS5",),
        ("Action", "Adventure", "Open World"),
        (
            "https://www.playstation.com/en-us/games/marvels-spider-man-2/",
            "https://www.playstation.com/en-us/support/games/marvels-spider-man-2-pc-support/",
        ),
        "Peter Parker and Miles Morales swing across Marvel's New York and "
        "confront new threats using their distinct Spider-Man abilities.",
        steam_names=("Marvel's Spider-Man 2",),
    ),
    PlaystationCatalogEntry(
        "playstation:detroit-become-human",
        "Detroit: Become Human",
        ("PS4",),
        ("Adventure", "Choices Matter", "Sci-fi"),
        (
            "https://www.playstation.com/en-us/games/detroit-become-human/",
            "https://www.quanticdream.com/en/detroit-become-human",
            "https://store.steampowered.com/app/1222140/",
        ),
        "Three android protagonists face consequential choices in a branching "
        "story set in a futuristic Detroit.",
        2018,
        steam_names=("Detroit: Become Human",),
    ),
)

# Third-party releases keep the platform filter useful across genres and publishers.
_THIRD_PARTY: tuple[PlaystationCatalogEntry, ...] = (
    PlaystationCatalogEntry(
        "playstation:elden-ring",
        "Elden Ring",
        ("PS4", "PS5"),
        ("RPG", "Action RPG", "Open World", "Souls-like"),
        (
            "https://www.playstation.com/en-us/games/elden-ring/",
            "https://store.steampowered.com/app/1245620/",
        ),
        "A Tarnished explores the Lands Between, develops a character and confronts "
        "formidable enemies in a fantasy action RPG.",
        release_year=2022,
        steam_names=("ELDEN RING",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202110/2000/phvVT0qZfcRms5qDAk0SI3CM.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:dark-souls-iii",
        "Dark Souls III",
        ("PS4",),
        ("RPG", "Action", "Adventure"),
        (
            "https://www.playstation.com/en-us/games/dark-souls-iii/",
            "https://store.steampowered.com/app/374320/",
        ),
        "Explore a ruined world of fading fire and battle colossal enemies with "
        "weapons, magic and a developing character.",
        release_year=2016,
        steam_names=("DARK SOULS III",),
        cover_url=(
            "https://image.api.playstation.com/"
            "cdn/UP0700/CUSA03388_00/v8JlD8KcQUtTqaLBmpFnj1ESRR5zMkLk.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:sekiro-shadows-die-twice",
        "Sekiro: Shadows Die Twice",
        ("PS4",),
        ("Action", "Adventure", "Stealth"),
        (
            "https://www.playstation.com/en-us/games/sekiro-shadows-die-twice/",
            "https://store.steampowered.com/app/814380/",
            "https://support.activision.com/sekiro/articles/"
            "boss-rematches-gauntlet-and-more-added-to-sekiro",
        ),
        "A shinobi seeks to rescue his young lord, using swordplay, stealth and "
        "prosthetic tools in a reimagined late-1500s Japan.",
        release_year=2019,
        steam_names=("Sekiro: Shadows Die Twice - GOTY Edition",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/rnd/202010/2723/knxU5uU5aKvQChKX5OvWtSGC.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:lies-of-p",
        "Lies of P",
        ("PS4", "PS5"),
        ("RPG", "Action", "Souls-like", "Dark Fantasy"),
        (
            "https://www.playstation.com/en-us/games/lies-of-p/",
            "https://store.steampowered.com/app/1627720/",
        ),
        "A puppet explores the ruined city of Krat, adapting weapons and making "
        "consequential choices in a dark reworking of Pinocchio.",
        release_year=2023,
        steam_names=("Lies of P",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202305/2308/06b354c8015b3c71e54f43aa883aab4641285d4a917346"
            "81.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:armored-core-vi-fires-of-rubicon",
        "Armored Core VI: Fires of Rubicon",
        ("PS4", "PS5"),
        ("Action", "Adventure", "Mechs"),
        (
            "https://www.playstation.com/en-us/games/armored-core-6-fires-of-rubicon/",
            "https://store.steampowered.com/app/1888160/",
        ),
        "Customize a mech and undertake mercenary missions across Rubicon 3, adapting "
        "its weapons and parts for mobile, three-dimensional battles.",
        release_year=2023,
        steam_names=("ARMORED CORE VI FIRES OF RUBICON",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202304/2800/f9336cf87ddc9d5996606fd2e7f5e4e6a6bbc5131845d6"
            "65.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:final-fantasy-xvi",
        "Final Fantasy XVI",
        ("PS5",),
        ("RPG", "Action RPG", "Dark Fantasy"),
        (
            "https://www.playstation.com/en-us/games/final-fantasy-xvi/",
            "https://store.steampowered.com/app/2515020/",
        ),
        "Clive Rosfield journeys through Valisthea in a dark fantasy action RPG "
        "shaped by powerful Eikons and a quest for vengeance.",
        release_year=2023,
        steam_names=("FINAL FANTASY XVI",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202211/2904/NspyF8og84Div2VMShXI4cV7.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:final-fantasy-vii-rebirth",
        "Final Fantasy VII Rebirth",
        ("PS5",),
        ("RPG", "Adventure", "Party-Based RPG"),
        (
            "https://www.playstation.com/en-us/games/final-fantasy-vii-rebirth/",
            "https://store.steampowered.com/app/2909400/",
        ),
        "Cloud and his companions explore the world beyond Midgar, combining their "
        "abilities in battle as they pursue Sephiroth.",
        release_year=2024,
        steam_names=("FINAL FANTASY VII REBIRTH",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202308/3005/6de6b1c4b0c475b5c28fd2011655ab8206ed846926fa16"
            "71.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:metaphor-refantazio",
        "Metaphor: ReFantazio",
        ("PS4", "PS5"),
        ("RPG", "Turn-Based Combat", "Party-Based RPG"),
        (
            "https://www.playstation.com/en-us/games/metaphor-refantazio/",
            "https://store.steampowered.com/app/2679460/",
        ),
        "Journey through a fantasy kingdom during a royal election, building "
        "relationships and awakening Archetypes in a party RPG with turn-based and "
        "real-time combat.",
        release_year=2024,
        steam_names=("Metaphor: ReFantazio",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202405/2406/672cc5f97e84c564649093d4f6a3726f328e0de1814ab2"
            "e0.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:persona-5-royal",
        "Persona 5 Royal",
        ("PS4", "PS5"),
        ("RPG", "Turn-Based Combat", "Party-Based RPG"),
        (
            "https://www.playstation.com/en-us/games/persona-5-royal/",
            "https://store.steampowered.com/app/1687950/",
        ),
        "The Phantom Thieves balance daily life in Tokyo with turn-based dungeon "
        "battles in an expanded release featuring additional characters and story.",
        release_year=2020,
        steam_names=("Persona 5 Royal",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/img/cfn/11307WJ4TkwLDkBEJni04tu81UlL-PCQsfaFYBDLvZaC_STUeyp_1A7wJ"
            "fHHj_XDoedOwpH3zh_JuU7HEiy63dDA31I4ymKb.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:persona-3-reload",
        "Persona 3 Reload",
        ("PS4", "PS5"),
        ("RPG", "Party-Based RPG"),
        (
            "https://www.playstation.com/en-us/games/persona-3-reload/",
            "https://store.steampowered.com/app/2161700/",
        ),
        "A student discovers the Dark Hour, develops bonds with companions and "
        "battles Shadows in a reimagining of Persona 3.",
        release_year=2024,
        steam_names=("Persona 3 Reload",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202307/2601/85487475426de191c3c100b47ddc61f77c515b51394827"
            "2e.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:street-fighter-6",
        "Street Fighter 6",
        ("PS4", "PS5"),
        ("Fighting",),
        (
            "https://www.playstation.com/en-us/games/street-fighter-6/",
            "https://store.steampowered.com/app/1364780/",
        ),
        "Learn the Drive system and develop your fighting style across Fighting "
        "Ground, the World Tour adventure and the Battle Hub.",
        release_year=2023,
        steam_names=("Street Fighter 6",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202211/1407/XFU0aPBvtm3W2od1ZvhByAOv.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:tekken-8",
        "Tekken 8",
        ("PS5",),
        ("Fighting", "3D Fighter"),
        (
            "https://www.playstation.com/en-us/games/tekken-8/",
            "https://store.steampowered.com/app/1778820/",
        ),
        "A 3D fighting game that encourages aggressive play through the Heat system "
        "as the Mishima family conflict continues.",
        release_year=2024,
        steam_names=("TEKKEN 8",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202308/0312/aff71a0ced271048f5079b1fcf715bcb45110efc13e970"
            "4a.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:mortal-kombat-1",
        "Mortal Kombat 1",
        ("PS5",),
        ("Fighting",),
        (
            "https://www.playstation.com/en-us/games/mortal-kombat-1/",
            "https://store.steampowered.com/app/1971870/",
        ),
        "Fight through a universe reborn by Fire God Liu Kang, combining a main "
        "fighter with supporting Kameo fighters.",
        release_year=2023,
        steam_names=("Mortal Kombat 1",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202305/1515/1cc63f4f4b2c9a9852fabefba4ca7eea936b1ef7867811"
            "a5.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:dragon-ball-sparking-zero",
        "Dragon Ball: Sparking! Zero",
        ("PS5",),
        ("Fighting", "3D Fighter", "Anime"),
        (
            "https://www.playstation.com/en-us/games/dragon-ball-sparking-zero/",
            "https://store.steampowered.com/app/1790600/",
        ),
        "Dragon Ball fighters unleash signature techniques in three-dimensional arena "
        "battles with destructible environments.",
        release_year=2024,
        steam_names=("DRAGON BALL: Sparking! ZERO",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202405/2216/cbb03393f0ab1149f2b89a8194ce19e596a24fa5bec652"
            "6a.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:monster-hunter-wilds",
        "Monster Hunter Wilds",
        ("PS5",),
        ("Action", "Hunting", "Co-op"),
        (
            "https://www.playstation.com/en-us/games/monster-hunter-wilds/",
            "https://store.steampowered.com/app/2246340/",
        ),
        "Track and hunt monsters in changing environments, crafting equipment and "
        "exploring the relationship between people and the wild.",
        release_year=2025,
        steam_names=("Monster Hunter Wilds",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202409/0506/aa5c40ba185302dfcc88edc276a876fdc6c516c4db07ec"
            "9d.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:black-myth-wukong",
        "Black Myth: Wukong",
        ("PS5",),
        ("RPG", "Action RPG", "Adventure"),
        (
            "https://www.playstation.com/en-us/games/black-myth-wukong/",
            "https://store.steampowered.com/app/2358720/",
        ),
        "The Destined One confronts legendary foes with staff techniques, spells and "
        "transformations in an action RPG rooted in Chinese mythology.",
        release_year=2024,
        steam_names=("Black Myth: Wukong",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202405/2117/bd406f42e9352fdb398efcf21a4ffe575b2306ac40089d"
            "21.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:clair-obscur-expedition-33",
        "Clair Obscur: Expedition 33",
        ("PS5",),
        ("RPG", "Turn-Based Combat", "Party-Based RPG"),
        (
            "https://www.playstation.com/en-us/games/clair-obscur--expedition-33/",
            "https://store.steampowered.com/app/1903340/",
        ),
        "An expedition sets out to stop the Paintress in a fantasy RPG combining "
        "turn-based party battles with real-time dodges, parries and attacks.",
        release_year=2025,
        steam_names=("Clair Obscur: Expedition 33",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202501/2217/e5833a53529ff9879e87689f1e8b04d45ba7e6c97fa791"
            "e2.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:baldurs-gate-3",
        "Baldur's Gate 3",
        ("PS5",),
        ("RPG", "Party-Based RPG", "Turn-Based Combat", "Choices Matter"),
        (
            "https://www.playstation.com/en-us/games/baldurs-gate-3/",
            "https://store.steampowered.com/app/1086940/",
        ),
        "Gather a party in the Forgotten Realms and confront a mind flayer infection "
        "through consequential choices and turn-based battles.",
        release_year=2023,
        steam_names=("Baldur's Gate 3",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202302/2321/ba706e54d68d10a0eb6ab7c36cdad9178c58b7fb7bb03d"
            "28.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:cyberpunk-2077",
        "Cyberpunk 2077",
        ("PS4", "PS5"),
        ("RPG", "Action RPG", "Open World"),
        (
            "https://www.playstation.com/en-us/games/cyberpunk-2077/",
            "https://store.steampowered.com/app/1091500/",
        ),
        "Become a cybernetically enhanced mercenary in Night City, choosing "
        "equipment, relationships and approaches through an open-world action RPG.",
        steam_names=("Cyberpunk 2077",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202111/3013/cKZ4tKNFj9C00giTzYtH8PF1.png"
        ),
    ),
    PlaystationCatalogEntry(
        "playstation:monster-hunter-world",
        "Monster Hunter: World",
        ("PS4",),
        ("Action", "Hunting", "Co-op"),
        (
            "https://www.playstation.com/en-us/games/monster-hunter-world/",
            "https://store.steampowered.com/app/582010/",
        ),
        "Track creatures in the New World, use the environment during hunts and craft "
        "improved equipment from gathered materials, alone or cooperatively.",
        release_year=2018,
        steam_names=("Monster Hunter: World",),
        cover_url=(
            "https://image.api.playstation.com/"
            "vulcan/ap/rnd/202507/3004/ae416e3ce779b403fd2c901187d93c0f19f0472820e0f8"
            "4f.png"
        ),
    ),
)

PLAYSTATION_CATALOG: tuple[PlaystationCatalogEntry, ...] = _EXISTING + _DISCOVERY + _THIRD_PARTY


def _normalize_name(name: str) -> str:
    normalized = unicodedata.normalize("NFKC", name.translate(str.maketrans("", "", "™®℠")))
    return "".join(character for character in normalized.casefold() if character.isalnum())


_BY_NAME: dict[str, PlaystationCatalogEntry] = {}
for _entry in PLAYSTATION_CATALOG:
    for _name in (_entry.name, *_entry.aliases):
        _key = _normalize_name(_name)
        if _key in _BY_NAME and _BY_NAME[_key].catalog_id != _entry.catalog_id:
            raise ValueError(f"Ambiguous PlayStation catalog alias: {_name}")
        _BY_NAME[_key] = _entry


def lookup_playstation_catalog(name: str) -> PlaystationCatalogEntry | None:
    """Match exact typography/explicit aliases, never strip edition/platform words.

    steam_names is an equivalence allowlist for publication, not a history alias
    list: a bare historical 'God of War' cannot disambiguate 2005 from 2018.
    """
    return _BY_NAME.get(_normalize_name(name))


def registry_title_keys() -> frozenset[str]:
    """Projection title keys (``profile.connected.title_key``) of every entry's name, alias
    and Steam name: the keys the reviewed registry owns, which an IGDB-driven row must not
    take over. Imported lazily because ``profile.connected`` imports this module."""
    from hyperion.profile.connected import title_key

    keys = {
        title_key(name)
        for entry in PLAYSTATION_CATALOG
        for name in (entry.name, *entry.aliases, *entry.steam_names)
    }
    keys.discard("")
    return frozenset(keys)


__all__ = [
    "PLAYSTATION_CATALOG",
    "PlaystationCatalogEntry",
    "lookup_playstation_catalog",
    "registry_title_keys",
]
