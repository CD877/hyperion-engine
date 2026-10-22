"""Another edition of an owned or played game is not a discovery; sequels still are."""

from dataclasses import replace

import pytest

from hyperion.recommender.editions import edition_base_key


@pytest.mark.parametrize(
    ("edition", "played"),
    [
        ("The Outer Worlds: Spacer's Choice Edition", "The Outer Worlds"),
        ("The Elder Scrolls V: Skyrim Special Edition", "The Elder Scrolls V: Skyrim"),
        ("Devil May Cry 4 Special Edition", "Devil May Cry 4"),
        ("FINAL FANTASY XV WINDOWS EDITION", "FINAL FANTASY XV"),
        ("Darksiders II Deathinitive Edition", "Darksiders II"),
        ("Grim Fandango Remastered", "Grim Fandango"),
        ("Ghost of Tsushima DIRECTOR'S CUT", "Ghost of Tsushima"),
        ("Tomb Raider Game of the Year", "Tomb Raider"),
        ("Nioh: Complete Edition", "Nioh"),
    ],
)
def test_edition_phrases_collapse_to_the_played_title(edition, played):
    assert edition_base_key(edition) == edition_base_key(played)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Fable Anniversary", "Fable"),
        ("Risen 2: Dark Waters", "Risen"),
        ("Fallout 3", "Fallout 4"),
        ("Dark Souls III", "Dark Souls II"),
        ("Mass Effect Legendary Edition", "Mass Effect 2"),
        ("Tomb Raider: Legend", "Tomb Raider"),
    ],
)
def test_sequels_subtitles_and_new_games_stay_distinct(left, right):
    assert edition_base_key(left) != edition_base_key(right)


def test_ranking_holds_back_another_edition_but_keeps_owned_and_sequels():
    from tests.recommender.test_pipeline_parity import cand, data, eligible_ids, rank, req

    inputs = replace(
        data(),
        current_owned_app_ids=frozenset({30}),
        played_edition_keys=frozenset({edition_base_key("The Outer Worlds")}),
    )
    candidates = [
        replace(cand(10), name="The Outer Worlds: Spacer's Choice Edition"),
        replace(cand(11), name="The Outer Worlds 2"),
        replace(cand(30), name="The Outer Worlds"),
    ]
    traces = {t.app_id: t for t in rank(candidates, inputs, req(scope="either"))}
    assert "edition_of_played" in traces[10].exclusion_codes
    assert traces[11].eligible and traces[30].eligible
    assert eligible_ids(rank(candidates, inputs, req(scope="discovery"))) == [11]
