from datetime import UTC, datetime

from hyperion.data_versions import bump_ingestion_revision
from hyperion.profile.contracts import ProfileBuildResult
from hyperion.profile.models import PlayerProfile
from hyperion.profile.service import get_profile_snapshot

NOW = datetime(2026, 10, 15, tzinfo=UTC)


async def build(session, steam_id, **kwargs):
    return ProfileBuildResult(PlayerProfile(steam_id=steam_id, computed_at=kwargs["as_of"]), (), ())


async def test_cache_version_invalidates_immutably(db_factory, account_generations):
    async def get():
        async with db_factory.begin() as s:
            return await get_profile_snapshot(
                s,
                101,
                NOW,
                expected_auth_generation=account_generations[101],
                builder=build,
                builder_version="test-v1",
            )

    first = await get()
    same = await get()
    assert first.snapshot_id == same.snapshot_id
    async with db_factory.begin() as s:
        await bump_ingestion_revision(s, 101, expected_auth_generation=account_generations[101])
    second = await get()
    assert first.snapshot_id != second.snapshot_id
    assert second.ingestion_revision == first.ingestion_revision + 1
    assert first.profile_version != second.profile_version


async def test_facets_state_preserve_observation_but_declarations_rebuild(
    db_factory, account_generations
):
    from hyperion.models.data_version import UserDataVersion
    from hyperion.models.user_preference import UserPreference

    async def get():
        async with db_factory.begin() as s:
            return await get_profile_snapshot(
                s,
                101,
                NOW,
                expected_auth_generation=account_generations[101],
                builder=build,
                builder_version="test-v1",
            )

    first = await get()
    async with db_factory.begin() as s:
        s.add(
            UserPreference(
                steam_id=101,
                auth_generation=account_generations[101],
                revision=1,
                declared_input_revision=0,
                facet_weights={"strategy": 0.5},
            )
        )
        (await s.get(UserDataVersion, 101)).state_revision += 1
    assert (await get()).snapshot_id == first.snapshot_id
    async with db_factory.begin() as s:
        row = await s.get(UserPreference, 101)
        row.timezone = "UTC"
        row.declared_input_revision += 1
    second = await get()
    assert second.snapshot_id != first.snapshot_id
    async with db_factory.begin() as s:
        row = await s.get(UserPreference, 101)
        row.typical_available_minutes = 60
        row.declared_input_revision += 1
    assert (await get()).snapshot_id != second.snapshot_id


async def test_profile_publish_retries_changed_catalog_and_failure_retains_old(
    db_factory, account_generations
):
    from sqlalchemy import select

    from hyperion.data_versions import bump_catalog_version
    from hyperion.models.profile_snapshot import ProfileSnapshotRow

    calls = []

    async def changing(s, user, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            await bump_catalog_version(s)
        return await build(s, user, **kwargs)

    async with db_factory.begin() as s:
        first = await get_profile_snapshot(
            s,
            101,
            NOW,
            expected_auth_generation=account_generations[101],
            builder=changing,
            builder_version="v1",
        )
    assert len(calls) == 2

    async def broken(s, user, **kwargs):
        raise ValueError("synthetic")

    import pytest

    with pytest.raises(ValueError):
        async with db_factory.begin() as s:
            await get_profile_snapshot(
                s,
                101,
                NOW,
                expected_auth_generation=account_generations[101],
                builder=broken,
                builder_version="v2",
            )
    async with db_factory() as s:
        rows = list((await s.scalars(select(ProfileSnapshotRow))).all())
        assert [row.id for row in rows] == [first.snapshot_id]
