"""Explicit state changes leave imported observations untouched."""

from dataclasses import replace

import pytest

from hyperion.models import CatalogGame, OwnedGame
from hyperion.models.data_version import UserDataVersion
from hyperion.preferences.contracts import UserGameState


async def test_state_cas_undo_and_tenant_scoping(db_factory, account_generations):
    from hyperion.preferences.service import (
        RevisionConflict,
        get_game_state,
        list_game_states,
        replace_game_state,
    )

    generation = account_generations[101]
    async with db_factory.begin() as s:
        s.add_all(
            [
                CatalogGame(app_id=10, name="Minimal identity"),
                OwnedGame(steam_id=101, app_id=10, playtime_forever=120),
            ]
        )
    async with db_factory.begin() as s:
        original = await get_game_state(s, 101, 10, expected_auth_generation=generation)
        assert original == UserGameState(10)
        changed = await replace_game_state(
            s, 101, 10, 0, replace(original, status="playing"), expected_auth_generation=generation
        )
        assert (
            changed.revision == 1 and changed.source == "user_report" and changed.enjoyment is None
        )
    async with db_factory.begin() as s:
        assert (
            await replace_game_state(s, 101, 10, 1, changed, expected_auth_generation=generation)
            == changed
        )
        assert (await s.get(UserDataVersion, 101)).state_revision == 1
    with pytest.raises(RevisionConflict):
        async with db_factory.begin() as s:
            await replace_game_state(s, 101, 10, 0, changed, expected_auth_generation=generation)
    async with db_factory.begin() as s:
        undone = await replace_game_state(
            s, 101, 10, 1, original, expected_auth_generation=generation
        )
        assert undone.status == "unknown" and undone.revision == 2
        assert (await s.get(UserDataVersion, 101)).state_revision == 2
        assert (await s.get(OwnedGame, (101, 10))).playtime_forever == 120
        assert (
            await list_game_states(s, 202, expected_auth_generation=account_generations[202])
        ) == {}


async def test_unknown_catalog_id_cannot_create_state(db_factory, account_generations):
    from hyperion.preferences.service import UnknownCatalogGame, get_game_state, replace_game_state

    for action in (get_game_state, replace_game_state):
        with pytest.raises(UnknownCatalogGame):
            async with db_factory.begin() as s:
                args = (
                    (s, 101, 98765)
                    if action == get_game_state
                    else (s, 101, 98765, 0, UserGameState(98765))
                )
                await action(*args, expected_auth_generation=account_generations[101])


async def test_state_insert_race_noop_and_rollback_are_atomic(db_factory, account_generations):
    import asyncio

    from hyperion.preferences.service import RevisionConflict, get_game_state, replace_game_state

    generation = account_generations[101]
    async with db_factory.begin() as s:
        s.add(CatalogGame(app_id=20, name="Minimal catalog identity without telemetry"))
    async with db_factory.begin() as s:
        assert (
            await replace_game_state(
                s, 101, 20, 0, UserGameState(20), expected_auth_generation=generation
            )
        ).revision == 0
        assert await s.get(UserDataVersion, 101) is None

    async def save(status):
        try:
            async with db_factory.begin() as s:
                return await replace_game_state(
                    s,
                    101,
                    20,
                    0,
                    UserGameState(20, status=status),
                    expected_auth_generation=generation,
                )
        except RevisionConflict as error:
            return error

    result = await asyncio.gather(save("playing"), save("paused"))
    assert sum(isinstance(value, RevisionConflict) for value in result) == 1
    async with db_factory() as s:
        before = await get_game_state(s, 101, 20, expected_auth_generation=generation)
        assert (await s.get(UserDataVersion, 101)).state_revision == 1
        assert await s.get(OwnedGame, (101, 20)) is None
    with pytest.raises(RuntimeError, match="failure after write"):
        async with db_factory.begin() as s:
            await replace_game_state(
                s, 101, 20, 1, replace(before, excluded=True), expected_auth_generation=generation
            )
            raise RuntimeError("failure after write")
    async with db_factory() as s:
        assert await get_game_state(s, 101, 20, expected_auth_generation=generation) == before
        assert (await s.get(UserDataVersion, 101)).state_revision == 1


async def test_state_reads_and_writes_reject_erased_generation(db_factory, account_generations):
    from uuid import uuid4

    from sqlalchemy import delete

    from hyperion.auth.models import User
    from hyperion.preferences.service import (
        AccountContextChanged,
        get_game_state,
        list_game_states,
        replace_game_state,
    )

    old = account_generations[101]
    async with db_factory.begin() as s:
        await s.execute(delete(User).where(User.steam_id == 101))
        s.add(User(steam_id=101, auth_generation=uuid4()))
        s.add(CatalogGame(app_id=10, name="Minimal"))
    for action, args in (
        (get_game_state, (101, 10)),
        (list_game_states, (101,)),
        (replace_game_state, (101, 10, 0, UserGameState(10, excluded=True))),
    ):
        with pytest.raises(AccountContextChanged):
            async with db_factory.begin() as s:
                await action(s, *args, expected_auth_generation=old)
