"""Public PSN metadata must enrich real games without matching different editions."""

from dataclasses import FrozenInstanceError
from urllib.parse import urlsplit

import pytest

from hyperion.decision.facets import extract_facets
from hyperion.profile.playstation_metadata import (
    is_known_playstation_game,
    lookup_playstation_metadata,
)


@pytest.mark.parametrize(
    ("name", "tag"),
    [
        ("Bloodborne", "Action RPG"),
        ("The Last of Us Remastered", "Action"),
        ("Until Dawn", "Horror"),
        ("Uncharted The Nathan Drake Collection", "Adventure"),
        ("FIFA15", "Football (Soccer)"),
        ("FIFA17", "Sports"),
        ("The Last Guardian", "Adventure"),
        ("Bound", "Platformer"),
        ("Guilty Gear Xrd -Revelator-", "Fighting"),
        ("Persona5", "JRPG"),
        ("Shadow of the Colossus", "Adventure"),
        ("UNDER NIGHT IN-BIRTH Exe:Late[st]", "2D Fighter"),
        ("The Last of Us PartII", "Stealth"),
        ("Marvel's Spider-Man", "Action"),
        ("Crash Team Racing Nitro-Fueled", "Racing"),
        ("Tekken6", "Fighting"),
        ("ASTRO's PLAYROOM", "Platformer"),
        ("Demon's Souls", "Action RPG"),
        ("Grand Theft AutoV (PlayStation5)", "Open World"),
        ("R4 Ridge Racer Type4", "Racing"),
        ("Sword of the Sea", "Adventure"),
        ("Dragon Age Inquisition", "RPG"),
        ("Resident Evil Revelations2", "Survival Horror"),
        ("Red Dead Redemption2", "Adventure"),
        ("GreedFall", "RPG"),
        ("Guilty Gear -Strive-", "Fighting"),
    ],
)
def test_curated_games_have_supported_metadata_and_primary_provenance(name, tag):
    metadata = lookup_playstation_metadata(name)
    assert metadata is not None
    assert tag in metadata.tags
    assert metadata.description
    assert metadata.source_urls
    assert is_known_playstation_game(name)
    for url in metadata.source_urls:
        parsed = urlsplit(url)
        assert parsed.scheme == "https"
        assert parsed.hostname is not None
        assert any(
            parsed.hostname == domain or parsed.hostname.endswith("." + domain)
            for domain in (
                "playstation.com",
                "ea.com",
                "atlus.com",
                "arcsystemworks.com",
                "aksysgames.com",
                "crashbandicoot.com",
                "spiders-games.com",
                "focus-entmt.com",
                "rockstargames.com",
            )
        )


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("  BLOODBORNE\u2122\u00ae  ", "Bloodborne"),
        ("\uff30\uff45\uff52\uff53\uff4f\uff4e\uff41\u3000\uff15", "Persona 5"),
        ("The Last of Us\u2122 Part \u2161", "The Last of Us Part II"),
        ("Marvel\u2019s Spider\u2011Man", "Marvel's Spider-Man"),
        ("GUILTY GEAR \u2013STRIVE\u2013", "Guilty Gear -Strive-"),
        ("Uncharted\u2122: The Nathan Drake Collection", "Uncharted: The Nathan Drake Collection"),
        ("EA SPORTS\u2122 FIFA 15", "FIFA 15"),
        ("EA SPORTS\u2122 FIFA 17", "FIFA 17"),
        ("Until Dawn 2015", "Until Dawn"),
        ("Until Dawn (PS4)", "Until Dawn"),
        ("Shadow of the Colossus (PS4)", "Shadow of the Colossus"),
        ("Demon\u2019s Souls (PS5)", "Demon's Souls"),
        ("Grand Theft Auto V (PS5)", "Grand Theft Auto V (PlayStation 5)"),
        ("R4 RIDGE RACER TYPE 4\u00ae PS4 & PS5", "R4 Ridge Racer Type 4"),
    ],
)
def test_exact_typographic_and_explicit_platform_aliases(alias, canonical):
    metadata = lookup_playstation_metadata(alias)
    assert metadata is not None
    assert metadata.name == canonical


@pytest.mark.parametrize(
    "different_title",
    [
        "Bloodborne 2",
        "Bloodborne The Old Hunters",
        "Bloodborne Soundtrack",
        "The Last of Us",
        "The Last of Us Part I",
        "The Last of Us Part II Remastered",
        "Until Dawn (2024)",
        "Until Dawn (PS5)",
        "Until Dawn: Rush of Blood",
        "Uncharted Drake's Fortune",
        "Uncharted Legacy of Thieves Collection",
        "Persona 5 Royal",
        "Persona 5 Strikers",
        "Guilty Gear Xrd REV 2",
        "UNDER NIGHT IN-BIRTH Exe:Late[cl-r]",
        "Shadow of the Colossus (PS2)",
        "Demon's Souls (PS3)",
        "Marvel's Spider-Man Remastered",
        "Marvel's Spider-Man 2",
        "Crash Team Racing",
        "Grand Theft Auto V (PS4)",
        "Grand Theft Auto Online",
        "Ridge Racer",
        "GreedFall 2",
        "FIFA 15 Demo",
        "FIFA 16",
        "FIFA 18",
        "TEKKEN 7",
    ],
)
def test_sequels_remakes_collections_and_addons_are_not_fuzzy_matched(different_title):
    assert lookup_playstation_metadata(different_title) is None
    assert not is_known_playstation_game(different_title)


@pytest.mark.parametrize("name", ["", " \t\n", "Netflix", "YouTube", "Unknown Future Game"])
def test_media_and_unknown_titles_have_no_invented_metadata(name):
    assert lookup_playstation_metadata(name) is None
    assert not is_known_playstation_game(name)


def test_bloodborne_metadata_reaches_existing_action_rpg_and_souls_facets():
    metadata = lookup_playstation_metadata("Bloodborne")
    assert metadata is not None
    facets = extract_facets(dict.fromkeys(metadata.tags, 1), metadata.name)
    assert "action_rpg" in facets
    assert "soulslike" in facets


def test_callers_cannot_mutate_shared_metadata():
    metadata = lookup_playstation_metadata("Bloodborne")
    assert metadata is not None
    with pytest.raises(FrozenInstanceError):
        metadata.name = "Another game"
    assert lookup_playstation_metadata("Bloodborne").name == "Bloodborne"
