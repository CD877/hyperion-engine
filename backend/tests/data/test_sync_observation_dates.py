from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from hyperion.catalog.feature_contracts import make_encoder_input
from hyperion.catalog.store import publish_catalog_changes
from hyperion.data_versions import get_catalog_version
from hyperion.ingestion.client import SteamApiClient
from hyperion.ingestion.errors import SteamApiError
from hyperion.ingestion.parsers import AchievementPctRow, AchievementRow, OwnedGameRow
from hyperion.ingestion.store import reconcile_library, upsert_achievement_pcts, upsert_achievements
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.profile.evidence import profile_evidence_out
from hyperion.profile.service import get_profile_snapshot
from hyperion.sync.budget import ProviderBudget

NOW = datetime(2026, 10, 15, tzinfo=UTC)


async def test_two_imports_refresh_unlock_and_percentage_observation_dates(
    db_factory, account_generations
):
    row = AchievementRow(101, 1, "rare", True, NOW - timedelta(days=3))
    async with db_factory.begin() as s:
        await upsert_achievements(s, [row], observed_at=NOW - timedelta(days=2))
        await upsert_achievement_pcts(
            s, [AchievementPctRow(1, "rare", 20)], observed_at=NOW - timedelta(days=2)
        )
    async with db_factory.begin() as s:
        await upsert_achievements(
            s, [replace(row, unlock_time=NOW - timedelta(days=1))], observed_at=NOW
        )
        await upsert_achievement_pcts(s, [AchievementPctRow(1, "rare", 5)], observed_at=NOW)
    async with db_factory() as s:
        unlock = await s.get(PlayerUnlock, (101, "steam", "1", "rare"))
        pct = await s.get(GameAchievementPct, (1, "rare"))
        assert unlock.updated_at == NOW
        assert pct.updated_at == NOW


async def test_cached_public_rows_keep_original_source_observed_time(db_factory, fake_redis):
    class Budget(ProviderBudget):
        async def acquire(self):
            pass

    calls = []
    clock = [NOW - timedelta(days=1)]

    async def handler(request):
        calls.append(1)
        return httpx.Response(
            200, json={"achievementpercentages": {"achievements": [{"name": "rare", "percent": 5}]}}
        )

    async with SteamApiClient(
        _transport=httpx.MockTransport(handler), _budget=Budget(), _now=lambda: clock[0]
    ) as client:
        first = await client.get_achievement_percentages(1)
        clock[0] = NOW
        cached = await client.get_achievement_percentages(1)
    assert len(calls) == 1
    assert first[0].observed_at == cached[0].observed_at == NOW - timedelta(days=1)
    async with db_factory.begin() as s:
        await upsert_achievement_pcts(s, cached, observed_at=NOW)
    async with db_factory() as s:
        assert (await s.get(GameAchievementPct, (1, "rare"))).updated_at == NOW - timedelta(days=1)


async def test_shared_percent_change_rebuilds_other_account_profile_but_noop_rollback_do_not(
    db_factory, account_generations
):
    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            [OwnedGameRow(101, 1, 100, 100, 0, 0, 0, None, "One")],
            uuid4(),
            NOW,
            expected_auth_generation=account_generations[101],
        )
        s.add(OwnedGame(steam_id=101, app_id=1, playtime_forever=100))
        await upsert_achievements(
            s,
            [AchievementRow(101, 1, "rare", True, NOW - timedelta(days=3))],
            observed_at=NOW - timedelta(days=2),
        )
        await upsert_achievement_pcts(
            s, [AchievementPctRow(1, "rare", 20)], observed_at=NOW - timedelta(days=2)
        )

    async def profile():
        async with db_factory.begin() as s:
            return await get_profile_snapshot(
                s, 101, NOW, expected_auth_generation=account_generations[101]
            )

    first = await profile()
    async with db_factory.begin() as s:
        before = await get_catalog_version(s)
        await upsert_achievement_pcts(s, [AchievementPctRow(1, "rare", 5)], observed_at=NOW)
        assert await get_catalog_version(s) != before
    second = await profile()
    assert second.snapshot_id != first.snapshot_id
    observations = {
        o["id"]: o
        for o in profile_evidence_out(second.profile, second.profile_version)["observations"]
    }
    assert observations["rare_unlock_exposure"]["value"] == 5
    assert datetime.fromisoformat(observations["rare_unlock_exposure"]["observed_at"]) == NOW
    assert datetime.fromisoformat(
        observations["achievement_unlock_ratio"]["observed_at"]
    ) == NOW - timedelta(days=2)
    original = profile_evidence_out(first.profile, first.profile_version)
    original_rare = next(o for o in original["observations"] if o["id"] == "rare_unlock_exposure")
    assert original_rare["value"] == 20
    assert datetime.fromisoformat(original_rare["observed_at"]) == NOW - timedelta(days=2)
    async with db_factory.begin() as s:
        stable = await get_catalog_version(s)
        await upsert_achievement_pcts(s, [AchievementPctRow(1, "rare", 5)], observed_at=NOW)
        assert await get_catalog_version(s) == stable
    async with db_factory() as s:
        await upsert_achievement_pcts(s, [AchievementPctRow(1, "rare", 3)], observed_at=NOW)
        await s.rollback()
    assert (await profile()).snapshot_id == second.snapshot_id


async def test_malformed_second_tag_map_preserves_published_tags_and_vector(db_factory, fake_redis):
    from hyperion.catalog.tag_details import _fetch_tags

    replies = [{"tags": {"RPG": 4}}, {"tags": {"RPG": "malformed"}}, {"tags": {"Strategy": 7}}]

    async def handler(request):
        return httpx.Response(200, json=replies.pop(0))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        tags = await _fetch_tags(client, 1)
        async with db_factory.begin() as s:
            key = make_encoder_input("One", tags).input_hash
            s.add(
                CatalogGame(
                    app_id=1,
                    name="One",
                    tags=tags,
                    metadata_status="minimal",
                    canonical_input_hash=key,
                    embedding_input_hash=key,
                    embedding_encoder_version="synthetic",
                    embedding=[1.0] + [0.0] * 383,
                )
            )
        async with db_factory() as s:
            published = await get_catalog_version(s)
        with pytest.raises(SteamApiError):
            malformed = await _fetch_tags(client, 1)
            async with db_factory.begin() as s:
                await publish_catalog_changes(s, 1, {"tags": malformed})
    async with db_factory() as s:
        row = await s.get(CatalogGame, 1)
        assert row.tags == {"RPG": 4} and row.embedding is not None
        assert row.embedding_input_hash == key
        assert await get_catalog_version(s) == published
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        changed = await _fetch_tags(client, 1)
    async with db_factory.begin() as s:
        assert await publish_catalog_changes(s, 1, {"tags": changed})
        assert await get_catalog_version(s) != published
    async with db_factory() as s:
        row = await s.get(CatalogGame, 1)
        assert row.tags == {"Strategy": 7}
        assert row.embedding is None and row.embedding_input_hash is None
