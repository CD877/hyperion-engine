"""Every existing owner table is present in export and absent after erasure."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, text

from hyperion.db import Base
from hyperion.models.achievement_sync_coverage import AchievementSyncCoverage
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.excluded_game import ExcludedGame
from hyperion.models.favourite import (
    UserFavouriteDuelRow,
    UserFavouritePassRow,
    UserFavouriteRow,
    UserFavouriteShelfSkipRow,
)
from hyperion.models.gog import GogConnection, GogEvidence, GogStream
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.owned_game import OwnedGame
from hyperion.models.platform_identity import PlatformIdentity
from hyperion.models.player_summary import PlayerSummary
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.models.profile_snapshot import ProfileSnapshotRow, ProfileSourceFeature
from hyperion.models.psn import PsnConnection, PsnEvidence, PsnSourceIdentity, PsnStream
from hyperion.models.recommendation_event import ActivityObservation, RecommendationObservationLink
from hyperion.models.recommendation_feedback import RecommendationFeedback
from hyperion.models.sync_job import SyncJob, SyncRequest
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.models.user_preference import UserPreference
from hyperion.models.xbox import XboxConnection, XboxEvidence, XboxStream
from hyperion.privacy.service import erase_user_data, export_user_data
from hyperion.privacy.tables import EXPORT_COLUMNS, LEGACY_OWNERS
from hyperion.private_api_contract import EventCreate
from hyperion.recommendation_events.service import record_event


async def test_all_owned_tables_export_erase_and_other_owner_unchanged(
    db_factory, account_generations, saved_run_factory, fake_redis
):
    now = datetime(2026, 10, 16, tzinfo=UTC)
    from hyperion.models.game_achievement_pct import GameAchievementPct

    async with db_factory.begin() as db:
        db.add(GameAchievementPct(app_id=730, api_name="SHARED", percent=50))
        if await db.get(CatalogGame, 9731) is None:
            db.add(CatalogGame(app_id=9731, name="Second favourite"))
    for owner in (101, 202):
        run = await saved_run_factory(steam_id=owner)
        generation = account_generations[owner]
        async with db_factory.begin() as db:
            profile = await db.scalar(
                select(ProfileSnapshotRow).where(ProfileSnapshotRow.steam_id == owner)
            )
            common = {"steam_id": owner, "auth_generation": generation}
            psn = PsnConnection(
                **common, id=uuid4(), account_id=str(owner), credentials=b"PSN-SECRET-SENTINEL"
            )
            xbox = XboxConnection(
                **common, id=uuid4(), account_id=str(owner), credentials=b"XBOX-SECRET-SENTINEL"
            )
            gog = GogConnection(
                **common,
                id=uuid4(),
                account_id=str(owner),
                online_id="gog-" + str(owner),
                credentials=b"GOG-SECRET-SENTINEL",
            )
            db.add_all([psn, xbox, gog])
            await db.flush()
            db.add_all(
                [
                    PsnStream(**common, connection_id=psn.id, kind="games", available_at=now),
                    PsnEvidence(
                        **common,
                        connection_id=psn.id,
                        kind="game",
                        source_key="PPSA1",
                        data={"name": "Private game"},
                        observed_at=now,
                    ),
                    XboxStream(**common, connection_id=xbox.id, kind="titles", available_at=now),
                    XboxEvidence(
                        **common,
                        connection_id=xbox.id,
                        kind="title",
                        source_key="1",
                        data={"name": "Private title"},
                        observed_at=now,
                    ),
                    GogStream(**common, connection_id=gog.id, kind="games", available_at=now),
                    GogEvidence(
                        **common,
                        connection_id=gog.id,
                        kind="game",
                        source_key="1207658930",
                        data={"title": "Private GOG game"},
                        observed_at=now,
                    ),
                ]
            )
            await db.flush()
            db.add(
                PsnSourceIdentity(
                    **common, connection_id=psn.id, source_kind="game", source_key="PPSA1"
                )
            )
            job = SyncJob(
                **common,
                id=uuid4(),
                snapshot_at=now,
                achievement_checkpoint={"pending_ids": [730], "cursor": 0},
            )
            membership = LibraryMembershipSnapshot(
                **common,
                id=uuid4(),
                revision=1,
                complete=True,
                include_played_free_games=True,
                game_count=1,
                source_job_id=job.id,
                observed_at=now,
            )
            observation = ActivityObservation(
                **common,
                id=uuid4(),
                source_job_id=job.id,
                app_id=730,
                kind="playtime_increased",
                before_value=10,
                after_value=20,
                observed_at=now,
            )
            db.add_all([job, membership, observation])
            await db.flush()
            from hyperion.models.catalog_feature import CatalogFeature

            feature = await db.scalar(select(CatalogFeature.feature_hash))
            db.add_all(
                [
                    SyncRequest(**common, request_id=uuid4(), job_id=job.id),
                    CurrentLibraryMembership(
                        **common,
                        app_id=730,
                        present=True,
                        revision=1,
                        last_seen_snapshot_id=membership.id,
                        reconciled_snapshot_id=membership.id,
                    ),
                    AchievementSyncCoverage(
                        **common, app_id=730, last_outcome="blocked", next_due_at=now
                    ),
                    UserPreference(**common, facet_weights={"rpg": 1.2}),
                    UserFavouriteRow(**common, prompt_key="comfort", app_id=730),
                    UserFavouritePassRow(**common, app_id=9731),
                    UserFavouriteShelfSkipRow(**common, prompt_key="soundtrack"),
                    UserFavouriteDuelRow(
                        **common, low_app_id=730, high_app_id=9731, choice="neither"
                    ),
                    UserGameStateRow(
                        **common, app_id=730, status="playing", note="private-owner-" + str(owner)
                    ),
                    ProfileSourceFeature(
                        **common,
                        snapshot_id=profile.id,
                        app_id=730,
                        feature_hash=feature,
                        base_weight=1,
                        recent_weight=0,
                        tag_contributions={},
                        facet_contributions={},
                    ),
                    RecommendationObservationLink(
                        **common,
                        observation_id=observation.id,
                        impression_id=run.items[0].impression_id,
                        app_id=730,
                        attribution_kind="temporal_association",
                    ),
                    OwnedGame(steam_id=owner, app_id=730, playtime_forever=20),
                    PlaytimeSnapshot(
                        steam_id=owner,
                        app_id=730,
                        snapshot_at=now - timedelta(days=500),
                        playtime_forever=100,
                    ),
                    ExcludedGame(
                        steam_id=owner,
                        app_id=730,
                        platform="historical-platform" * 5,
                        notes="historical-note" * 100,
                    ),
                    PlatformIdentity(
                        user_steam_id=owner,
                        platform="psn",
                        external_id="identity-" + str(owner),
                        auth_payload_encrypted=b"PROVIDER-SECRET-SENTINEL",
                    ),
                    PlayerSummary(
                        steam_id=owner,
                        persona_name="Synthetic",
                        avatar_url="https://example.invalid/a",
                        profile_url="https://example.invalid/p",
                    ),
                    PlayerUnlock(
                        steam_id=owner,
                        source="steam",
                        source_game_key="730",
                        api_name="A",
                        achieved=True,
                    ),
                    RecommendationFeedback(
                        user_steam_id=owner,
                        app_id=730,
                        mode="playstyle",
                        rank=1,
                        score=0.5,
                        verdict="PLAY_NEXT",
                        shown_reason="old",
                        user_action="played",
                        feedback_note="legacy-" + str(owner),
                    ),
                ]
            )
            await record_event(
                db,
                owner,
                run.run_id,
                EventCreate(
                    event_id=uuid4(),
                    impression_id=run.items[0].impression_id,
                    kind="started_reported",
                ),
                now,
                expected_auth_generation=generation,
            )
    async with export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        raw = b"".join([chunk async for chunk in stream])
    export = json.loads(raw)
    assert set(EXPORT_COLUMNS) == set(export) - {"schema_version", "steam_id", "exported_at"}
    assert all(export[table] for table in EXPORT_COLUMNS)
    assert len(export["catalog_features"]) == 1
    assert b"PROVIDER-SECRET-SENTINEL" not in raw
    assert b"PSN-SECRET-SENTINEL" not in raw
    assert b"XBOX-SECRET-SENTINEL" not in raw
    assert b"GOG-SECRET-SENTINEL" not in raw
    assert b"private-owner-202" not in raw and b"legacy-202" not in raw
    assert export["recommendation_feedback"][0]["provenance"] == "legacy_client_report"
    assert export["playtime_snapshots"][0]["playtime_forever"] == 100
    assert len(export["excluded_games"][0]["platform"]) > 40
    expected = {}
    async with db_factory() as db:
        for name in EXPORT_COLUMNS:
            if name == "catalog_features":
                continue
            owner = LEGACY_OWNERS.get(name, "steam_id")
            expected[name] = await db.scalar(
                text(f'SELECT count(*) FROM "{name}" WHERE "{owner}"=202')
            )
    await erase_user_data(
        db_factory, fake_redis, 101, expected_auth_generation=account_generations[101]
    )
    async with db_factory() as db:
        for name, count in expected.items():
            owner = LEGACY_OWNERS.get(name, "steam_id")
            assert (
                await db.scalar(text(f'SELECT count(*) FROM "{name}" WHERE "{owner}"=101')) == 0
            ), name
            assert (
                await db.scalar(text(f'SELECT count(*) FROM "{name}" WHERE "{owner}"=202')) == count
            ), name
        assert await db.scalar(text("SELECT count(*) FROM catalog_features")) == 1
        assert await db.scalar(text("SELECT count(*) FROM game_achievement_pcts")) == 1
    # Schema additions cannot silently escape the lifecycle inventory.
    for table in Base.metadata.tables.values():
        if "steam_id" in table.c or "user_steam_id" in table.c:
            assert table.name in EXPORT_COLUMNS
