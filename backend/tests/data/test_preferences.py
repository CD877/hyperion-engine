"""SQL revision and account-lifetime regressions for explicit corrections."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from hyperion.auth.models import User
from hyperion.models.user_preference import UserPreference


async def test_preference_cas_noop_and_declaration_revisions(db_factory, account_generations):
    from hyperion.preferences.service import RevisionConflict, get_preferences, replace_preferences

    generation = account_generations[101]
    async with db_factory.begin() as s:
        neutral = await replace_preferences(s, 101, 0, {}, expected_auth_generation=generation)
        assert neutral.revision == 0
        first = await replace_preferences(
            s, 101, 0, {"jrpg": 1.2}, expected_auth_generation=generation
        )
        assert (first.revision, first.declared_input_revision) == (1, 0)
    async with db_factory.begin() as s:
        assert (
            await replace_preferences(s, 101, 1, {"jrpg": 1.2}, expected_auth_generation=generation)
            == first
        )
    with pytest.raises(RevisionConflict) as error:
        async with db_factory.begin() as s:
            await replace_preferences(s, 101, 0, {"jrpg": 1.2}, expected_auth_generation=generation)
    assert error.value.current_revision == 1
    async with db_factory.begin() as s:
        declared = await replace_preferences(
            s,
            101,
            1,
            {"jrpg": 1.2},
            timezone="Europe/London",
            typical_available_minutes=30,
            expected_auth_generation=generation,
        )
        assert (declared.revision, declared.declared_input_revision) == (2, 1)
        reset = await replace_preferences(s, 101, 2, {}, expected_auth_generation=generation)
        assert (reset.revision, reset.declared_input_revision) == (3, 2)
    async with db_factory() as s:
        assert (
            await get_preferences(s, 202, expected_auth_generation=account_generations[202])
        ).facet_weights == {}
        assert (await get_preferences(s, 101, expected_auth_generation=generation)) == reset


async def test_concurrent_revision_zero_and_stale_noop_cannot_overwrite(
    db_factory, account_generations
):
    from hyperion.preferences.service import RevisionConflict, replace_preferences

    async def save(weights):
        try:
            async with db_factory.begin() as s:
                return await replace_preferences(
                    s, 101, 0, weights, expected_auth_generation=account_generations[101]
                )
        except RevisionConflict as error:
            return error

    results = await asyncio.gather(save({"jrpg": 1.2}), save({"jrpg": 0.5}))
    assert sum(isinstance(r, RevisionConflict) for r in results) == 1
    winner = next(r for r in results if not isinstance(r, RevisionConflict))
    async with db_factory() as s:
        row = await s.get(UserPreference, 101)
        assert row.revision == 1 and row.facet_weights == dict(winner.facet_weights)
    with pytest.raises(RevisionConflict):
        async with db_factory.begin() as s:
            await replace_preferences(
                s, 101, 0, {}, expected_auth_generation=account_generations[101]
            )


async def test_erased_generation_cannot_read_or_write_recreated_account(
    db_factory, account_generations
):
    from hyperion.preferences.service import (
        AccountContextChanged,
        get_preferences,
        replace_preferences,
    )

    old = account_generations[101]
    async with db_factory.begin() as s:
        await s.execute(delete(User).where(User.steam_id == 101))
        s.add(User(steam_id=101, auth_generation=uuid4()))
    for action in (get_preferences, replace_preferences):
        with pytest.raises(AccountContextChanged):
            async with db_factory.begin() as s:
                args = (s, 101) if action == get_preferences else (s, 101, 0, {"jrpg": 1.2})
                await action(*args, expected_auth_generation=old)
    async with db_factory() as s:
        assert (await s.scalars(select(UserPreference))).all() == []


async def test_user_lock_blocks_erasure_until_correction_transaction_ends(
    db_factory, account_generations
):
    from hyperion.preferences.service import replace_preferences

    async with db_factory() as writer:
        async with writer.begin():
            await replace_preferences(
                writer, 101, 0, {"jrpg": 1.2}, expected_auth_generation=account_generations[101]
            )

            async def erase():
                async with db_factory.begin() as s:
                    await s.execute(delete(User).where(User.steam_id == 101))

            pending = asyncio.create_task(erase())
            await asyncio.sleep(0.1)
            assert not pending.done()
        await asyncio.wait_for(pending, timeout=3)
    async with db_factory() as s:
        assert await s.get(UserPreference, 101) is None


async def test_failed_transaction_retains_previous_preferences(db_factory, account_generations):
    from hyperion.preferences.service import get_preferences, replace_preferences

    generation = account_generations[101]
    async with db_factory.begin() as s:
        before = await replace_preferences(
            s, 101, 0, {"jrpg": 1.2}, expected_auth_generation=generation
        )
    with pytest.raises(RuntimeError, match="failed save"):
        async with db_factory.begin() as s:
            await replace_preferences(
                s,
                101,
                1,
                {"jrpg": 0.5},
                timezone="Europe/London",
                expected_auth_generation=generation,
            )
            raise RuntimeError("failed save")
    async with db_factory() as s:
        assert await get_preferences(s, 101, expected_auth_generation=generation) == before
