"""The report's live quick_check list: snapshot facts, then this request's own filters."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from hyperion.auth.models import User
from hyperion.data_versions import bump_ingestion_revision
from hyperion.decision.quick_check import Flagged, load_flagged, load_quick_check
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.profile_snapshot import ProfileSnapshotRow
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.preferences.contracts import UserGameState
from hyperion.preferences.service import replace_game_state
from hyperion.profile import service as profiles

AT = datetime(2026, 11, 5, 12, tzinfo=UTC)
LONG_AGO = AT - timedelta(days=300)
RECENT = AT - timedelta(days=5)

# app, name, minutes, last played
LIBRARY = [
    (1, "Chrono Trigger", 60, LONG_AGO),  # asked about
    (2, "Played Last Week", 60, RECENT),  # not idle
    (3, "Long Played", 6000, LONG_AGO),  # not little play
    (4, "Street Fighter V NEW CFN Beta", 30, LONG_AGO),  # a beta client
    (5, "Already Answered", 45, LONG_AGO),  # has a state row
    (6, "In This Report", 45, LONG_AGO),  # a current pick
    (7, "Never Launched", 0, None),  # unplayed
    (8, "Doom", 90, LONG_AGO),  # asked about
]


@pytest.fixture
async def library(db_factory, account_generations):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add_all(
            CatalogGame(app_id=app, name=name, tags={"Action": 10}, positive=100, negative=0)
            for app, name, _, _ in LIBRARY
        )
        await db.flush()
        db.add_all(
            OwnedGame(steam_id=101, app_id=app, playtime_forever=minutes, rtime_last_played=last)
            for app, _, minutes, last in LIBRARY
        )
    async with db_factory.begin() as db:
        await replace_game_state(
            db,
            101,
            5,
            0,
            UserGameState(5, note="Quick check: skipped"),
            expected_auth_generation=generation,
        )
    return generation


async def snapshot(db_factory, generation):
    async with db_factory.begin() as db:
        await profiles.get_profile_snapshot(db, 101, AT, expected_auth_generation=generation)


async def asked(db_factory, generation, picked=frozenset({6}), now=AT):
    async with db_factory() as db:
        return await load_flagged(db, 101, picked, now, expected_auth_generation=generation)


async def test_the_report_asks_about_only_the_games_every_rule_allows(db_factory, library):
    await snapshot(db_factory, library)
    found = await asked(db_factory, library)
    assert {f.app_id for f in found} == {1, 8}
    by_app = {f.app_id: f for f in found}
    assert by_app[1].name == "Chrono Trigger" and by_app[1].hours == 1.0
    assert by_app[8].hours == 1.5 and by_app[8].last_played == LONG_AGO


async def test_a_current_pick_is_not_asked_about_but_returns_when_it_is_not_picked(
    db_factory, library
):
    await snapshot(db_factory, library)
    assert 6 not in {f.app_id for f in await asked(db_factory, library)}
    assert 6 in {f.app_id for f in await asked(db_factory, library, picked=frozenset())}


async def test_an_answer_removes_the_game_on_the_next_read_without_a_new_snapshot(
    db_factory, library
):
    await snapshot(db_factory, library)
    async with db_factory.begin() as db:
        await replace_game_state(
            db,
            101,
            1,
            0,
            UserGameState(1, note="Quick check: want to play"),
            expected_auth_generation=library,
        )
        count = await db.scalar(select(func.count()).select_from(ProfileSnapshotRow))
    assert {f.app_id for f in await asked(db_factory, library)} == {8}
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == count


async def test_reading_never_builds_a_profile_but_uses_the_newest_matching_one(db_factory, library):
    # No snapshot: nothing to ask, and asking creates none.
    assert await asked(db_factory, library) == []
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == 0
    await snapshot(db_factory, library)
    # The profile version includes the day, but the next day's read still asks.
    tomorrow = AT + timedelta(days=1)
    assert {f.app_id for f in await asked(db_factory, library, now=tomorrow)} == {1, 8}
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == 1
    # Fresh ingestion makes the stored observations out of date: ask nothing until a rebuild.
    async with db_factory.begin() as db:
        await bump_ingestion_revision(db, 101, expected_auth_generation=library)
    assert await asked(db_factory, library) == []
    assert await asked(db_factory, library, now=tomorrow) == []


async def test_the_newest_of_several_matching_snapshots_wins(db_factory, library):
    await snapshot(db_factory, library)
    async with db_factory.begin() as db:
        await db.execute(
            update(OwnedGame)
            .where(OwnedGame.steam_id == 101, OwnedGame.app_id == 1)
            .values(playtime_forever=6000)
        )
    later = AT + timedelta(days=2)
    async with db_factory.begin() as db:
        await profiles.get_profile_snapshot(db, 101, later, expected_auth_generation=library)
    assert {f.app_id for f in await asked(db_factory, library, now=later)} == {8}
    # Reading with an older clock still takes the newest stored observations.
    assert {f.app_id for f in await asked(db_factory, library, now=AT)} == {8}


async def test_a_very_short_play_cannot_break_the_report(db_factory, library, monkeypatch):
    async def tiny(*args, **kwargs):
        return [Flagged(1, "Chrono Trigger", 0.0049, LONG_AGO)]

    monkeypatch.setattr("hyperion.decision.quick_check.load_flagged", tiny)
    async with db_factory() as db:
        [out] = await load_quick_check(db, 101, frozenset(), AT, expected_auth_generation=library)
    assert out.hours == 0.01


async def test_the_envelope_field_is_the_same_list_and_never_stored(db_factory, library):
    await snapshot(db_factory, library)
    async with db_factory() as db:
        out = await load_quick_check(db, 101, frozenset({6}), AT, expected_auth_generation=library)
    assert [(q.app_id, q.name, q.hours) for q in out] == sorted(
        [(1, "Chrono Trigger", 1.0), (8, "Doom", 1.5)],
        key=lambda q: [f.app_id for f in out].index(q[0]),
    )
    assert out[0].model_dump().keys() == {"app_id", "name", "hours"}


async def test_answers_erase_with_the_account(db_factory, library):
    cascades = {
        fk.ondelete for fk in UserGameStateRow.__table__.foreign_key_constraints if fk.ondelete
    }
    assert cascades == {"CASCADE"}
    async with db_factory.begin() as db:
        assert await db.scalar(select(func.count()).select_from(UserGameStateRow)) == 1
        await db.delete(await db.get(User, 101))
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(UserGameStateRow)) == 0
