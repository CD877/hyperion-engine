import json
from pathlib import Path

import pytest

from hyperion.catalog.igdb_vocabulary import (
    GAME_MODES,
    GENRES,
    IGDB_TAG_MAP_VERSION,
    MAX_KEYWORD_TAGS,
    PLAYER_PERSPECTIVES,
    THEMES,
    fold,
    keyword_tags,
    keyword_vocabulary,
    map_attributes,
    missing_targets,
)

FIXTURE = Path(__file__).parent / "fixtures" / "catalog_tag_vocabulary.json"


@pytest.fixture(scope="module")
def vocabulary() -> frozenset[str]:
    return frozenset(json.loads(FIXTURE.read_text(encoding="utf-8")))


def folded(vocabulary):
    return keyword_vocabulary(vocabulary)


def test_version_is_pinned():
    assert IGDB_TAG_MAP_VERSION == "igdb-tags-v1"


def test_every_mapped_target_exists_in_the_catalog_vocabulary(vocabulary):
    targets = {
        t
        for table in (GENRES, THEMES, PLAYER_PERSPECTIVES, GAME_MODES)
        for tags in table.values()
        for t in tags
    }
    assert targets <= vocabulary
    assert missing_targets(vocabulary) == frozenset()


def test_missing_targets_reports_what_a_smaller_live_vocabulary_lacks():
    assert "Fighting" in missing_targets(frozenset({"RPG"}))
    assert "RPG" not in missing_targets(frozenset({"RPG"}))


def test_spec_examples_map_exactly(vocabulary):
    tags = map_attributes(
        genres=["Shooter", "Role-playing (RPG)"],
        themes=["Science fiction", "Non-fiction"],
        player_perspectives=["First person"],
        game_modes=["Single player", "Co-operative"],
        keywords=["zombies", "martial-arts", "not a tag"],
        vocabulary=vocabulary,
    )
    assert tags == (
        "Shooter",
        "RPG",
        "Sci-fi",
        "First-Person",
        "Singleplayer",
        "Co-op",
        "Zombies",
        "Martial Arts",
    )


def test_multi_tag_entries_expand_in_table_order_and_dedupe_across_groups(vocabulary):
    tags = map_attributes(
        genres=["Real Time Strategy (RTS)", "Strategy", "Hack and slash/Beat 'em up"],
        themes=[],
        player_perspectives=["Bird view / Isometric", "Side view"],
        game_modes=["Split screen"],
        keywords=[],
        vocabulary=vocabulary,
    )
    assert tags == (
        "RTS",
        "Strategy",
        "Hack and Slash",
        "Beat 'em up",
        "Isometric",
        "Top-Down",
        "Side Scroller",
        "2D",
        "Split Screen",
        "Local Multiplayer",
    )


def test_unknown_igdb_names_and_unmapped_entries_add_nothing(vocabulary):
    assert (
        map_attributes(
            genres=["Made-up genre"],
            themes=["Non-fiction"],
            player_perspectives=["Auditory"],
            game_modes=[],
            keywords=[],
            vocabulary=vocabulary,
        )
        == ()
    )


def test_keywords_cap_at_eight_after_deduping_and_unknown_targets_are_dropped(vocabulary):
    keywords = ["zombies"] * 20 + [
        "ninja",
        "pirates",
        "mechs",
        "vampire",
        "dinosaurs",
        "superhero",
        "cats",
        "dog",
        "horses",
    ]
    result = keyword_tags(keywords, folded(vocabulary))
    assert MAX_KEYWORD_TAGS == 8 and len(result) == 8 and len(set(result)) == 8
    assert result[:3] == ("Zombies", "Ninja", "Pirates")
    assert (
        map_attributes(
            genres=["Fighting"],
            themes=[],
            player_perspectives=[],
            game_modes=[],
            keywords=[],
            vocabulary=frozenset({"RPG"}),
        )
        == ()
    )


def test_keywords_map_only_on_equal_folded_names(vocabulary):
    assert fold("Martial-Arts") == fold("martial arts") == "martialarts"
    result = keyword_tags(
        ["martial arts", "ninja turtles", "zombie"], keyword_vocabulary(vocabulary)
    )
    assert result == ("Martial Arts",)


def test_map_attributes_accepts_a_prebuilt_keyword_map_and_does_not_rebuild_it(
    vocabulary, monkeypatch
):
    from hyperion.catalog import igdb_vocabulary

    prebuilt = keyword_vocabulary(vocabulary)
    arguments = {
        "genres": ["Shooter"],
        "themes": [],
        "player_perspectives": [],
        "game_modes": [],
        "keywords": ["zombies", "martial arts", "not a tag"],
        "vocabulary": vocabulary,
    }
    expected = map_attributes(**arguments)
    assert expected == ("Shooter", "Zombies", "Martial Arts")

    def rebuilt(_):
        raise AssertionError("keyword map rebuilt")

    monkeypatch.setattr(igdb_vocabulary, "keyword_vocabulary", rebuilt)
    assert map_attributes(**arguments, keyword_vocab=prebuilt) == expected
