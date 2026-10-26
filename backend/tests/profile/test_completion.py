"""Completion is a cited provider record, never a proxy; the text rule fails closed."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from hyperion.evidence import CompletionSignal
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.psn import PsnEvidence
from hyperion.models.xbox import XboxEvidence
from hyperion.profile.completion import (
    MIN_FULL_SET,
    UnlockText,
    completion_from_unlocks,
    completion_text_matches,
    completions_by_app,
    playstation_completion,
    steam_completion,
    xbox_completion,
)
from hyperion.profile.connected import ConnectedGame, ConnectedHistory
from hyperion.profile.playstation_trophies import TrophyTitleClassification

NOW = datetime(2026, 10, 23, tzinfo=UTC)
EARLIER = NOW - timedelta(days=400)


# Every positive and negative below is real text from the account's PlayStation/Xbox
# evidence, plus the generic phrasings the rule must handle.
@pytest.mark.parametrize(
    "name,description",
    [
        ("Legacy Found! ", "Complete the Game"),
        ("THIS IS MY STORY", "Finish the game once"),
        ("Trust Only In The Force", "Complete the story"),
        ("Heal the World", "Finish the main story"),
        ("Showtime!", "Complete the game on Devil Hunter mode."),
        ("To Live or Die in Los Santos", "Completed the final mission."),
        ("The Minds That Emerged", "View the final credits."),
        (
            "Discovered the True Threat to Sera",
            "Completed all Acts of the Campaign (Any difficulty)",
        ),
        ("Bearer of the Curse", "Complete the Game on any Difficulty"),
        (None, "Beat the final boss"),
        ("Roll Credits", None),
        (None, "Watch the end credits"),
        (None, "See the true ending"),
        (None, "Reach the end of the game"),
        (None, "Complete the game for the first time"),
        (None, "Complete every chapter"),
        (None, "Complete all story chapters"),
        (None, "Clear the main storyline on Hard"),
        ("Recruit", "Complete all chapters on Amateur."),
        ("Promising Agent", "Complete the main story on Standard mode or higher."),
        ("Just A Memory Now", "Get ending 2."),
    ],
)
def test_text_that_says_finished_matches(name, description):
    assert completion_text_matches(name, description)


@pytest.mark.parametrize(
    "name,description",
    [
        ("And We're Back", "Completed the Prologue and watched opening credits"),
        ("Unfamiliar Skies", "Clear main quest chapter 1 of RPG mode"),
        ("Gone With The Windflare", "Killed 15 enemies using the environment during a windflare"),
        (None, "Complete all side missions"),
        (None, "Win a game"),
        (None, "Complete a story mission"),
        (None, "Complete the tutorial"),
        (None, "Finish 10 missions"),
        (None, "Complete the DLC story"),
        (None, "Complete chapter 12"),
        (None, "Complete the first chapter"),
        (None, "Complete the game in time trial mode"),
        (None, "Complete the campaign in New Game+"),
        (None, "Beat any boss"),
        ("Chapter 12 Done", "Complete the game"),  # a negative anywhere rejects the record
        # Real false positives caught on the 2026-10-26 live read:
        ("Worth Every Penny", "Acquire 1000 credits in one month."),
        ("Worlds Collide", 'Complete Story Mode chapter "Rescue Mission."'),
        ("Halfway There!", "Complete Story Mode 50%"),
        (None, "Complete the story mission"),
        (None, "Complete a campaign level"),
        (None, ""),
        (None, None),
        ("", "   "),
    ],
)
def test_partial_progress_and_other_modes_never_match(name, description):
    assert not completion_text_matches(name, description)


def unlock(key, name=None, description=None, when=NOW, kind=None):
    return UnlockText(key, name, description, when, kind)


def test_cited_text_outranks_platinum_which_outranks_a_full_set():
    full = dict(defined=MIN_FULL_SET, unlocked=MIN_FULL_SET)
    text = unlock("t", "Bittersweet", "Complete the game", NOW)
    plat = unlock("p", "Platinum", "Collect all trophies", EARLIER, "platinum")
    other = unlock("o", "Nope", "Kill 10 enemies", EARLIER)
    picked = completion_from_unlocks("playstation", "set", [other, plat, text], **full)
    assert picked == CompletionSignal(
        "playstation", "completion_unlock", "t", NOW, "Bittersweet", "Complete the game"
    )
    picked = completion_from_unlocks("playstation", "set", [other, plat], **full)
    assert picked.basis == "platinum" and picked.source_key == "p"
    picked = completion_from_unlocks("xbox", "set", [other], **full)
    assert picked == CompletionSignal(
        "xbox", "all_unlocks", "set", EARLIER, unlocked_count=5, total_count=5
    )


def test_a_small_or_incomplete_set_is_not_completion():
    rows = [unlock("a", "Nope", "Kill 10 enemies")]
    assert completion_from_unlocks("steam", "1", rows, defined=4, unlocked=4) is None
    assert completion_from_unlocks("steam", "1", rows, defined=5, unlocked=4) is None
    assert completion_from_unlocks("steam", "1", rows, defined=None, unlocked=5) is None
    assert completion_from_unlocks("steam", "1", [], defined=0, unlocked=0) is None


def test_the_earliest_cited_unlock_dates_the_completion():
    late = unlock("late", None, "Finish the game on Hard", NOW)
    early = unlock("early", None, "Complete the game", EARLIER)
    undated = unlock("undated", None, "View the credits", None)
    picked = completion_from_unlocks(
        "steam", "1", [undated, late, early], defined=None, unlocked=None
    )
    assert picked.source_key == "early" and picked.unlocked_at == EARLIER
    assert picked.sentence() == (
        "Finished on Steam: achievement (Complete the game), unlocked 2025-09-18."
    )


def steam_row(api, achieved=True, name=None, description=None, when=NOW):
    return PlayerUnlock(
        steam_id=101,
        source="steam",
        source_game_key="10",
        api_name=api,
        achieved=achieved,
        unlock_time=when if achieved else None,
        name=name,
        description=description,
    )


def test_steam_rows_without_text_can_only_prove_a_full_set():
    rows = [steam_row(f"a{i}") for i in range(5)]
    assert steam_completion(10, rows).basis == "all_unlocks"
    assert steam_completion(10, rows[:3], defined=5) is None
    assert steam_completion(10, rows[:3] + [steam_row("x", achieved=False)]) is None
    cited = steam_completion(
        10, rows[:2] + [steam_row("end", name="Fin", description="Beat the game")]
    )
    assert cited.basis == "completion_unlock" and cited.source_key == "end"
    assert cited.name == "Fin" and cited.platform == "steam"


def definition(title, trophy_id, name, detail, kind="bronze"):
    return PsnEvidence(
        kind="definition",
        source_key=f"{title}:{trophy_id}",
        observed_at=NOW,
        data={
            "trophyId": trophy_id,
            "title_key": title,
            "trophyName": name,
            "trophyDetail": detail,
            "trophyType": kind,
        },
    )


def earning(title, trophy_id, earned=True, when=NOW, kind="bronze"):
    return PsnEvidence(
        kind="earning",
        source_key=f"{title}:{trophy_id}",
        observed_at=NOW,
        data={
            "trophyId": trophy_id,
            "title_key": title,
            "earned": earned,
            "earnedDateTime": when.isoformat().replace("+00:00", "Z") if when else None,
            "trophyType": kind,
        },
    )


def test_playstation_earned_text_cites_the_trophy_and_platinum_closes_the_set():
    title = "trophy:NPWR13408_00"
    defs = [
        definition(title, 1, "Legacy Found! ", "Complete the Game", "silver"),
        definition(title, 2, "Collector", "Find 10 relics"),
        definition(title, 3, "Platinum", "Earn every trophy", "platinum"),
    ]
    picked = playstation_completion(title, defs, [earning(title, 1, when=EARLIER, kind="silver")])
    assert picked == CompletionSignal(
        "playstation",
        "completion_unlock",
        f"{title}:1",
        EARLIER,
        "Legacy Found! ",
        "Complete the Game",
    )
    assert picked.sentence() == (
        'Finished on PlayStation: trophy "Legacy Found! " (Complete the Game), unlocked 2025-09-18.'
    )
    # An unearned completion trophy proves nothing; the platinum alone is a signal.
    assert playstation_completion(title, defs, [earning(title, 1, earned=False)]) is None
    plat = playstation_completion(title, defs, [earning(title, 3, kind="platinum")])
    assert plat.basis == "platinum" and plat.name == "Platinum"
    # Two of two countable trophies is a full set too small to claim anything.
    both = [earning(title, 2)]
    assert playstation_completion(title, defs[1:], both) is None


def xbox_title(
    title_id, name="Halo 3", *, earned=None, total=None, score=None, maximum=None, connection=None
):
    data = {"name": name, "title_type": "Game", "title_id": title_id}
    for key, value in (
        ("earned_achievements", earned),
        ("total_achievements", total),
        ("current_gamerscore", score),
        ("max_gamerscore", maximum),
    ):
        if value is not None:
            data[key] = value
    return XboxEvidence(
        kind="title", source_key=title_id, connection_id=connection, observed_at=NOW, data=data
    )


def xbox_ach(title_id, ach_id, name, description, when=NOW, unlocked=True):
    return XboxEvidence(
        kind="achievement",
        source_key=f"{title_id}:{ach_id}",
        observed_at=NOW,
        data={
            "title_id": title_id,
            "name": name,
            "description": description,
            "unlocked": unlocked,
            "time_unlocked": when.isoformat() if when else None,
        },
    )


def test_xbox_text_then_full_gamerscore_with_the_best_identity_counted():
    first, second = uuid4(), uuid4()
    cited = xbox_completion(
        "552499398",
        [
            xbox_ach("552499398", "33", "And We're Back", "Completed the Prologue", EARLIER),
            xbox_ach("552499398", "9", "Hero", "Completed all Acts of the Campaign", NOW),
        ],
        [xbox_title("552499398", "Gears of War 4", earned=37, total=80)],
    )
    assert cited.basis == "completion_unlock" and cited.source_key == "552499398:9"
    # No text says finished; the 360-era title has no total but every point is earned.
    full = xbox_completion(
        "1297287142",
        [xbox_ach("1297287142", "1", "Landfall", "Complete the first mission", EARLIER)],
        [
            xbox_title("1297287142", earned=79, score=1750, maximum=1750, connection=first),
            xbox_title("1297287142", earned=3, total=79, connection=second),
        ],
    )
    assert full == CompletionSignal(
        "xbox", "all_unlocks", "1297287142", EARLIER, unlocked_count=79, total_count=79
    )
    assert full.sentence() == "Every achievement unlocked on Xbox (79 of 79), last 2025-09-18."
    partial = xbox_completion(
        "7", [], [xbox_title("7", earned=12, total=50, score=200, maximum=1000)]
    )
    assert partial is None


def game(app_id, *keys):
    return ConnectedGame(app_id, 60.0, None, NOW, tuple(keys))


def test_signals_reach_catalog_games_only_through_existing_history_joins():
    history = ConnectedHistory(
        games=(
            game(1245620, "xbox:552499398"),
            game(5, "CUSA00001_00"),
            game(6, "trophy-title:trophy:NPWR00002_00"),
        )
    )
    trophies = TrophyTitleClassification(
        represented={"trophy:NPWR00001_00": (("CUSA00001_00", True),)}
    )
    psn_a = CompletionSignal("playstation", "completion_unlock", "trophy:NPWR00001_00:1", EARLIER)
    psn_b = CompletionSignal("playstation", "platinum", "trophy:NPWR00002_00:9", NOW)
    psn_native = CompletionSignal("playstation", "completion_unlock", "trophy:NPWR00003_00:1", NOW)
    xbox = CompletionSignal(
        "xbox", "all_unlocks", "552499398", NOW, unlocked_count=5, total_count=5
    )
    steam = CompletionSignal(
        "steam", "all_unlocks", "1245620", NOW, unlocked_count=5, total_count=5
    )
    mapped = completions_by_app(
        history,
        trophies,
        steam={1245620: steam},
        playstation={
            "trophy:NPWR00001_00": psn_a,
            "trophy:NPWR00002_00": psn_b,
            "trophy:NPWR00003_00": psn_native,
        },
        xbox={"552499398": xbox, "999": xbox},
    )
    assert mapped == {5: (psn_a,), 6: (psn_b,), 1245620: (steam, xbox)}
    assert all(
        isinstance(signal.citation()["unlocked_at"], str)
        for signals in mapped.values()
        for signal in signals
    )


def test_platform_completions_projects_fetched_rows_per_platform_without_a_catalog():
    from hyperion.profile.completion import platform_completions

    title = "trophy:NPWR00001_00"
    psn_rows = [
        PsnEvidence(
            kind="title",
            source_key=title,
            observed_at=NOW,
            data={"trophyTitleName": "Dying Light", "trophyTitlePlatform": "PS4"},
        ),
        definition(title, 9, "Bittersweet", "Complete the game", "gold"),
        earning(title, 9, when=EARLIER, kind="gold"),
        PsnEvidence(kind="game", source_key="CUSA1", observed_at=NOW, data={"name": "x"}),
    ]
    xbox_rows = [
        xbox_title("1297287142", "Halo 3", earned=79, score=1750, maximum=1750),
        xbox_ach("1297287142", "1", "Landfall", "Complete the first mission", EARLIER),
        xbox_ach("7", "2", "Locked", "Complete the game", NOW, unlocked=False),
    ]
    steam_rows = [steam_row(f"a{i}") for i in range(5)] + [
        steam_row("end", name="Fin", description="Beat the game")
    ]
    platforms = platform_completions(steam_rows, {"10": 6}, psn_rows, xbox_rows)
    assert platforms.steam[10].basis == "completion_unlock"
    assert platforms.playstation[title].name == "Bittersweet"
    assert platforms.playstation_titles == {title: "Dying Light"}
    assert platforms.xbox["1297287142"].basis == "all_unlocks" and "7" not in platforms.xbox
    assert platforms.xbox_titles == {"1297287142": "Halo 3"}
    assert (platforms.steam_unlocked_rows, platforms.steam_text_rows) == (6, 1)
