"""Registry contracts keep discoverable games separate from played history/editions."""

import importlib
import importlib.util
import re
from dataclasses import FrozenInstanceError
from urllib.parse import urlsplit

import pytest


def _registry():
    assert importlib.util.find_spec("hyperion.catalog.playstation_registry") is not None, (
        "PlayStation discovery needs its own source-reviewed catalog"
    )
    return importlib.import_module("hyperion.catalog.playstation_registry")


def test_discovery_catalog_extends_beyond_existing_history_titles():
    registry = _registry()
    assert len(registry.PLAYSTATION_CATALOG) >= 78
    for name, platform, tag in (
        ("ASTRO BOT", "PS5", "3D Platformer"),
        ("Gran Turismo 7", "PS4", "Racing"),
        ("Dreams", "PS4", "Adventure"),
        ("inFAMOUS Second Son", "PS4", "Action"),
        ("inFAMOUS First Light", "PS4", "Action"),
        ("Gravity Rush Remastered", "PS4", "Adventure"),
        ("Gravity Rush 2", "PS4", "Action"),
        ("Ratchet & Clank (2016)", "PS4", "Shooter"),
        ("Sackboy: A Big Adventure", "PS5", "Platformer"),
    ):
        entry = registry.lookup_playstation_catalog(name)
        assert entry is not None
        assert platform in entry.platforms
        assert tag in entry.tags


@pytest.mark.parametrize(
    "name",
    [
        "Bloodborne",
        "The Last of Us Remastered",
        "Until Dawn",
        "Uncharted: The Nathan Drake Collection",
        "FIFA 15",
        "FIFA 17",
        "The Last Guardian",
        "Bound",
        "Guilty Gear Xrd -Revelator-",
        "Persona 5",
        "Shadow of the Colossus",
        "UNDER NIGHT IN-BIRTH Exe:Late[st]",
        "The Last of Us Part II",
        "Marvel's Spider-Man",
        "Crash Team Racing Nitro-Fueled",
        "Tekken 6",
        "ASTRO's PLAYROOM",
        "Demon's Souls",
        "Grand Theft Auto V (PlayStation 5)",
        "R4 Ridge Racer Type 4",
        "Sword of the Sea",
        "Dragon Age: Inquisition",
        "Resident Evil Revelations 2",
        "Red Dead Redemption 2",
        "GreedFall",
        "Guilty Gear -Strive-",
    ],
)
def test_every_previous_public_identity_is_in_the_discovery_catalog(name):
    from hyperion.profile.playstation_metadata import lookup_playstation_metadata

    entry = _registry().lookup_playstation_catalog(name)
    metadata = lookup_playstation_metadata(name)
    assert entry is not None and metadata is not None
    assert entry.name == metadata.name
    assert set(metadata.tags) <= set(entry.tags)
    assert entry.description == metadata.description


def test_publication_identifiers_and_destinations_are_unambiguous():
    entries = _registry().PLAYSTATION_CATALOG
    assert len({entry.catalog_id for entry in entries}) == len(entries)
    seen_names = {}
    for entry in entries:
        assert re.fullmatch(r"playstation:[a-z0-9]+(?:-[a-z0-9]+)*", entry.catalog_id)
        assert entry.name and entry.tags and entry.description
        assert entry.platforms and set(entry.platforms) <= {"PS4", "PS5"}
        assert entry.release_year is None or 1994 <= entry.release_year <= 2026
        assert entry.source_urls
        first = urlsplit(entry.source_urls[0])
        assert first.hostname in {
            "www.playstation.com",
            "store.playstation.com",
            "playstation.com",
        }
        for url in entry.source_urls:
            parsed = urlsplit(url)
            assert parsed.scheme == "https" and parsed.hostname
        for name in (entry.name, *entry.aliases):
            match = _registry().lookup_playstation_catalog(name)
            assert match is not None and match.catalog_id == entry.catalog_id
            assert name not in seen_names or seen_names[name] == entry.catalog_id
            seen_names[name] = entry.catalog_id


@pytest.mark.parametrize(
    ("alias", "identity"),
    [
        ("EA SPORTS™ FIFA15", "playstation:fifa-15"),
        ("ASTRO BOT™", "playstation:astro-bot"),
        ("Marvel’s Spider‑Man", "playstation:marvels-spider-man-ps4"),
        ("Until Dawn (PS4)", "playstation:until-dawn-2015"),
        ("Demon’s Souls (PS5)", "playstation:demons-souls-2020"),
        ("Ratchet & Clank (PS4)", "playstation:ratchet-and-clank-2016"),
        ("Ghost of Yotei", "playstation:ghost-of-yotei"),
        ("God of War (2018)", "playstation:god-of-war-2018"),
    ],
)
def test_typography_and_explicit_aliases_match_only_the_intended_release(alias, identity):
    entry = _registry().lookup_playstation_catalog(alias)
    assert entry is not None and entry.catalog_id == identity


@pytest.mark.parametrize(
    "unknown",
    [
        "",
        "Netflix",
        "Unknown Future Game",
        "FIFA 15 Demo",
        "FIFA 16",
        "Until Dawn (2024)",
        "Until Dawn (PS5)",
        "Demon's Souls (PS3)",
        "Shadow of the Colossus (PS2)",
        "Ratchet & Clank (2002)",
        "MediEvil (1998)",
        "Persona 5 Strikers",
        "Guilty Gear Xrd REV 2",
        "Marvel's Spider-Man Remastered",
        "Bloodborne The Old Hunters",
        "Uncharted: Drake's Fortune",
        "Horizon Zero Dawn",
        "Horizon Forbidden West Complete Edition",
        "Ghost of Yotei Complete Edition",
    ],
)
def test_unknown_media_dlc_and_other_editions_never_inherit_an_identity(unknown):
    assert _registry().lookup_playstation_catalog(unknown) is None


def test_remasters_and_collections_are_separate_recommendation_identities():
    lookup = _registry().lookup_playstation_catalog
    assert (
        lookup("The Last of Us Remastered").catalog_id != lookup("The Last of Us Part I").catalog_id
    )
    assert (
        lookup("The Last of Us Part II").catalog_id
        != lookup("The Last of Us Part II Remastered").catalog_id
    )
    assert (
        lookup("Uncharted: The Nathan Drake Collection").catalog_id
        != lookup("Uncharted: Legacy of Thieves Collection").catalog_id
    )


def test_pc_equivalences_are_explicit_and_do_not_merge_console_originals_into_remakes():
    lookup = _registry().lookup_playstation_catalog
    assert lookup("Returnal").steam_names == ("Returnal",)
    assert "God of War" in lookup("God of War (2018)").steam_names
    assert "Horizon Zero Dawn Remastered" in lookup("Horizon Zero Dawn Remastered").steam_names
    for name in (
        "Until Dawn",
        "Demon's Souls",
        "Marvel's Spider-Man",
        "Persona 5",
        "The Last of Us Remastered",
        "The Last of Us Part II",
        "Horizon Forbidden West",
    ):
        assert lookup(name).steam_names == ()


def test_registry_is_immutable_public_data_without_provider_or_account_claims():
    entry = _registry().lookup_playstation_catalog("ASTRO BOT")
    with pytest.raises(FrozenInstanceError):
        entry.name = "A different game"
    assert isinstance(_registry().PLAYSTATION_CATALOG, tuple)
    for forbidden in ("app_id", "psn_id", "np_title_id", "owned", "playtime", "reviews", "price"):
        assert not hasattr(entry, forbidden)
    assert entry.cover_url is None or urlsplit(entry.cover_url).scheme == "https"


@pytest.mark.parametrize(
    ("name", "platform", "steam_name"),
    [
        ("Elden Ring", "PS4", "ELDEN RING"),
        ("Dark Souls III", "PS4", "DARK SOULS III"),
        ("Sekiro: Shadows Die Twice", "PS4", "Sekiro: Shadows Die Twice - GOTY Edition"),
        ("Lies of P", "PS5", "Lies of P"),
        ("Armored Core VI: Fires of Rubicon", "PS4", "ARMORED CORE VI FIRES OF RUBICON"),
        ("Final Fantasy XVI", "PS5", "FINAL FANTASY XVI"),
        ("Final Fantasy VII Rebirth", "PS5", "FINAL FANTASY VII REBIRTH"),
        ("Metaphor: ReFantazio", "PS4", "Metaphor: ReFantazio"),
        ("Persona 5 Royal", "PS5", "Persona 5 Royal"),
        ("Persona 3 Reload", "PS4", "Persona 3 Reload"),
        ("Street Fighter 6", "PS4", "Street Fighter 6"),
        ("Tekken 8", "PS5", "TEKKEN 8"),
        ("Mortal Kombat 1", "PS5", "Mortal Kombat 1"),
        ("Dragon Ball: Sparking! Zero", "PS5", "DRAGON BALL: Sparking! ZERO"),
        ("Monster Hunter Wilds", "PS5", "Monster Hunter Wilds"),
        ("Black Myth: Wukong", "PS5", "Black Myth: Wukong"),
        ("Clair Obscur: Expedition 33", "PS5", "Clair Obscur: Expedition 33"),
        ("Baldur's Gate 3", "PS5", "Baldur's Gate 3"),
        ("Cyberpunk 2077", "PS4", "Cyberpunk 2077"),
        ("Monster Hunter: World", "PS4", "Monster Hunter: World"),
        ("Red Dead Redemption 2", "PS4", "Red Dead Redemption 2"),
        ("GreedFall", "PS5", "GreedFall"),
        ("Sword of the Sea", "PS5", "Sword of the Sea"),
        ("Resident Evil Revelations 2", "PS4", "Resident Evil Revelations 2"),
    ],
)
def test_third_party_playstation_candidates_can_join_the_same_pc_release(
    name, platform, steam_name
):
    entry = _registry().lookup_playstation_catalog(name)
    assert entry is not None
    assert platform in entry.platforms
    assert steam_name in entry.steam_names
    assert len(entry.source_urls) >= 2


def test_expanded_editions_do_not_replace_original_played_identities():
    lookup = _registry().lookup_playstation_catalog
    assert lookup("Persona 5").catalog_id != lookup("Persona 5 Royal").catalog_id
    assert not lookup("Persona 5").steam_names
    assert not lookup("Dragon Age: Inquisition").steam_names
    assert not lookup("UNDER NIGHT IN-BIRTH Exe:Late[st]").steam_names


def test_prominent_discovery_titles_have_verified_official_artwork():
    lookup = _registry().lookup_playstation_catalog
    for name in ("ASTRO BOT", "Gran Turismo 7", "Gravity Rush 2", "inFAMOUS Second Son"):
        assert urlsplit(lookup(name).cover_url).hostname == "image.api.playstation.com"


def test_every_catalog_destination_is_accepted_by_the_publication_contract():
    from hyperion.catalog.feature_contracts import StoreLink

    for entry in _registry().PLAYSTATION_CATALOG:
        assert (
            StoreLink(provider="playstation", url=entry.source_urls[0]).url == entry.source_urls[0]
        )
