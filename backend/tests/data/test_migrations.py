"""Real PostgreSQL preservation, owner fencing, and feature retention checks."""

import asyncio
import os
import sys
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from tests.db_fixtures import BACKEND, check_database
from tests.db_guard import parse_test_database


async def migration(engine, direction, revision):
    target = parse_test_database(os.environ)
    async with engine.connect() as conn:
        await check_database(conn, target)
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        direction,
        revision,
        cwd=BACKEND,
        env=dict(os.environ, DATABASE_URL=target.url),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    assert process.returncode == 0, (stdout + stderr).decode().replace(target.url, "<test-dsn>")


async def test_populated_0009_upgrade_preserves_legacy_rows_and_roundtrips(db_engine):
    await migration(db_engine, "downgrade", "0009")
    legacy = [
        "users",
        "catalog_games",
        "owned_games",
        "excluded_games",
        "recommendation_feedback",
        "player_summary",
        "player_unlocks",
        "playtime_snapshots",
        "platform_identities",
        "game_achievement_pcts",
    ]
    async with db_engine.begin() as conn:
        await conn.execute(text("INSERT INTO users (steam_id) VALUES (76561198000001001),(202)"))
        await conn.execute(
            text(
                "INSERT INTO catalog_games (app_id,name,tags,embedding) VALUES "
                "(10,'Original',jsonb_build_object('RPG',5),CAST(:vector AS vector))"
            ),
            {"vector": str([0.1] * 384)},
        )
        await conn.execute(
            text(
                "INSERT INTO owned_games "
                "(steam_id,app_id,playtime_forever,playtime_windows_forever,playtime_mac_forever,playtime_linux_forever,playtime_deck_forever)"
                " VALUES (202,10,100,80,10,10,0)"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO excluded_games (steam_id,app_id,platform,notes) VALUES "
                "(202,10,'PS5','Keep exact')"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO recommendation_feedback "
                "(user_steam_id,app_id,mode,rank,score,verdict,shown_reason,user_action)"
                " VALUES (202,10,'similar',1,0.7,'TRY','Original reason','played')"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO player_summary (steam_id,persona_name,avatar_url,profile_url) "
                "VALUES (202,'Synthetic','avatar','profile')"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO player_unlocks "
                "(steam_id,source,source_game_key,api_name,achieved) "
                "VALUES (202,'steam','10','FIRST',true)"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO playtime_snapshots "
                "(steam_id,app_id,snapshot_at,playtime_forever) "
                "VALUES (202,10,now(),100)"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO platform_identities "
                "(user_steam_id,platform,external_id) "
                "VALUES (202,'psn','synthetic-id')"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO game_achievement_pcts (app_id,api_name,percent) "
                "VALUES (10,'FIRST',50.0)"
            )
        )
        before = {
            name: (await conn.execute(text(f"SELECT to_jsonb(t) FROM {name} t ORDER BY 1::text")))
            .scalars()
            .all()
            for name in legacy
        }
    await migration(db_engine, "upgrade", "head")
    async with db_engine.connect() as conn:
        for name in legacy:
            after = (
                (await conn.execute(text(f"SELECT to_jsonb(t) FROM {name} t ORDER BY 1::text")))
                .scalars()
                .all()
            )
            for row in after:
                if name == "users":
                    row.pop("auth_generation")
                    row.pop("last_active_at")
                if name == "catalog_games":
                    for key in (
                        "canonical_input_hash",
                        "embedding_input_hash",
                        "embedding_encoder_version",
                        "metadata_status",
                        "catalog_id",
                        "playstation_catalog_id",
                        "platforms",
                        "store_links",
                    ):
                        row.pop(key)
                    # 0022 adds the worker's nullable metadata check; legacy rows gain NULLs.
                    assert row.pop("metadata_checked_at") is None
                    assert row.pop("metadata_outcome") is None
                if name == "player_unlocks":
                    # 0021 adds nullable provider text; legacy rows gain NULLs, nothing else.
                    assert row.pop("name") is None and row.pop("description") is None
            assert after == before[name], name
        generations = (
            (await conn.execute(text("SELECT auth_generation FROM users"))).scalars().all()
        )
        assert len(set(generations)) == 2 and None not in generations
        assert (
            await conn.scalar(
                text("SELECT embedding_input_hash FROM catalog_games WHERE app_id=10")
            )
            is None
        )
        state = (
            await conn.execute(
                text(
                    "SELECT excluded,status,platform,note FROM user_game_states WHERE steam_id=202"
                )
            )
        ).one()
        assert tuple(state) == (True, "unknown", "PS5", "Keep exact")
        assert await conn.scalar(text("SELECT count(*) FROM recommendation_events")) == 0
        prefs = (
            await conn.execute(
                text("SELECT facet_weights,timezone,declared_input_revision FROM user_preferences")
            )
        ).one()
        assert prefs[0]["netherrealm_cinematic_fighter"] == 0.4 and prefs[1:] == (None, 0)
    await migration(db_engine, "downgrade", "0009")
    async with db_engine.connect() as conn:
        for name in legacy:
            assert (
                await conn.execute(text(f"SELECT to_jsonb(t) FROM {name} t ORDER BY 1::text"))
            ).scalars().all() == before[name]
    await migration(db_engine, "upgrade", "head")


async def seed_account(session, steam_id):
    generation = uuid4()
    await session.execute(
        text("INSERT INTO users (steam_id,auth_generation) VALUES (:u,:g)"),
        {"u": steam_id, "g": generation},
    )
    return generation


async def test_membership_scope_and_generation_constraints(db_factory):
    async with db_factory() as db, db.begin():
        generation = await seed_account(db, 101)
    async with db_factory() as db, db.begin():
        with pytest.raises(IntegrityError):
            await db.execute(
                text(
                    "INSERT INTO library_membership_snapshots "
                    "(id,steam_id,auth_generation,revision,complete,request_app_ids,include_played_free_games,game_count,source_job_id,observed_at)"
                    " VALUES (:id,101,:g,1,true,ARRAY[10],true,1,:job,now())"
                ),
                {"id": uuid4(), "g": generation, "job": uuid4()},
            )
    async with db_factory() as db, db.begin():
        with pytest.raises(IntegrityError):
            await db.execute(
                text("INSERT INTO user_data_versions (steam_id,auth_generation) VALUES (101,:g)"),
                {"g": uuid4()},
            )


async def seed_run_graph(db_factory, *, recent_weight=12):
    from datetime import UTC, datetime

    from hyperion.models import (
        CatalogFeature,
        CatalogGame,
        ProfileSnapshotRow,
        ProfileSourceFeature,
        RecommendationCandidateFeature,
        RecommendationImpression,
        RecommendationRun,
        User,
    )

    now = datetime.now(UTC)
    async with db_factory() as db, db.begin():
        first, second = User(steam_id=101), User(steam_id=202)
        db.add_all([first, second, CatalogGame(app_id=10, name="Example")])
        await db.flush()
        feature = CatalogFeature(
            feature_hash="a" * 64,
            app_id=10,
            schema_version="v1",
            name="Example",
            tags={},
            facets=[],
            reviews=0,
        )
        profile = ProfileSnapshotRow(
            steam_id=101,
            auth_generation=first.auth_generation,
            profile_version="p",
            builder_version="b",
            ingestion_revision=0,
            catalog_version="1",
            as_of=now,
            profile={},
            provenance={},
        )
        db.add_all([feature, profile])
        await db.flush()
        source = ProfileSourceFeature(
            steam_id=101,
            auth_generation=first.auth_generation,
            snapshot_id=profile.id,
            app_id=10,
            feature_hash=feature.feature_hash,
            base_weight=1,
            recent_weight=recent_weight,
            tag_contributions={},
            facet_contributions={},
        )
        run = RecommendationRun(
            steam_id=101,
            auth_generation=first.auth_generation,
            profile_snapshot_id=profile.id,
            mode="similar",
            scope="library",
            context={},
            as_of=now,
            cache_key="key",
            versions={},
            policy_version="p",
            sampling_seed="s",
            force_refresh=False,
            content={},
        )
        db.add_all([source, run])
        await db.flush()
        impression = RecommendationImpression(
            steam_id=101,
            auth_generation=first.auth_generation,
            run_id=run.id,
            app_id=10,
            position=1,
            ownership="owned",
            shown_reason="Example",
            content={},
        )
        trace = RecommendationCandidateFeature(
            steam_id=101,
            auth_generation=first.auth_generation,
            run_id=run.id,
            app_id=10,
            feature_hash=feature.feature_hash,
            position=1,
            trace={},
        )
        db.add_all([impression, trace])
        await db.flush()
        return first.auth_generation, second.auth_generation, run.id, impression.id, profile.id


async def test_owner_safe_references_feature_retention_and_account_cascade(db_factory):
    first, second, run, impression, profile = await seed_run_graph(db_factory)
    async with db_factory() as db:
        assert await db.scalar(text("SELECT recent_weight FROM profile_source_features")) == 12
    cases = [
        (
            "INSERT INTO generation_claims (id,steam_id,auth_generation,"
            "normalized_key,lease_token,lease_until,status,run_id) "
            "VALUES (:id,202,:g,'key',:token,now(),'succeeded',:run)",
            {"id": uuid4(), "g": second, "token": uuid4(), "run": run},
        ),
        (
            "INSERT INTO recommendation_events (event_id,steam_id,auth_generation,"
            "run_id,impression_id,kind,source,payload_hash) "
            "VALUES (:id,202,:g,:run,:impression,'why_opened','client_interaction','hash')",
            {"id": uuid4(), "g": second, "run": run, "impression": impression},
        ),
        ("DELETE FROM catalog_features WHERE feature_hash=:hash", {"hash": "a" * 64}),
        ("DELETE FROM profile_snapshots WHERE id=:id", {"id": profile}),
    ]
    for sql, params in cases:
        async with db_factory() as db, db.begin():
            with pytest.raises(IntegrityError):
                await db.execute(text(sql), params)
    async with db_factory() as db, db.begin():
        await db.execute(text("DELETE FROM users WHERE steam_id=101"))
        for table in [
            "recommendation_runs",
            "recommendation_impressions",
            "recommendation_candidate_features",
            "profile_snapshots",
            "profile_source_features",
        ]:
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        assert await db.scalar(text("SELECT count(*) FROM catalog_features")) == 1
        assert await db.scalar(text("SELECT count(*) FROM users")) == 1


async def test_features_and_issued_run_cannot_be_rewritten(db_factory):
    _, _, run, _, _ = await seed_run_graph(db_factory)
    for sql, params in [
        (
            "UPDATE catalog_features SET name='Rewritten' WHERE feature_hash=:hash",
            {"hash": "a" * 64},
        ),
        ("UPDATE recommendation_runs SET content='{}' WHERE id=:id", {"id": run}),
    ]:
        async with db_factory() as db, db.begin():
            with pytest.raises(DBAPIError, match="immutable evidence row"):
                await db.execute(text(sql), params)


async def test_active_job_and_generation_claim_uniqueness(db_factory):
    from datetime import UTC, datetime

    from hyperion.models import GenerationClaim, SyncJob

    async with db_factory() as db, db.begin():
        generation = await seed_account(db, 101)
        db.add(SyncJob(steam_id=101, auth_generation=generation, snapshot_at=datetime.now(UTC)))
        db.add(
            GenerationClaim(
                steam_id=101,
                auth_generation=generation,
                normalized_key="key",
                lease_token=uuid4(),
                lease_until=datetime.now(UTC),
            )
        )
    for row in [
        SyncJob(steam_id=101, auth_generation=generation, snapshot_at=datetime.now(UTC)),
        GenerationClaim(
            steam_id=101,
            auth_generation=generation,
            normalized_key="key",
            lease_token=uuid4(),
            lease_until=datetime.now(UTC),
        ),
    ]:
        async with db_factory() as db, db.begin():
            db.add(row)
            with pytest.raises(IntegrityError):
                await db.flush()


async def test_dismissed_event_requires_scope_and_until_tomorrow_expiry(db_factory):
    from hyperion.models import RecommendationEvent

    generation, _, run, impression, _ = await seed_run_graph(db_factory)
    for scope in [None, "until_tomorrow"]:
        async with db_factory() as db, db.begin():
            db.add(
                RecommendationEvent(
                    steam_id=101,
                    auth_generation=generation,
                    event_id=uuid4(),
                    run_id=run,
                    impression_id=impression,
                    kind="dismissed",
                    source="client_interaction",
                    payload_hash="hash",
                    scope=scope,
                )
            )
            with pytest.raises(IntegrityError):
                await db.flush()


@pytest.mark.parametrize("recent_weight", [-1, float("nan"), float("inf")])
async def test_profile_source_sql_rejects_invalid_recent_weight(db_factory, recent_weight):
    with pytest.raises(IntegrityError):
        await seed_run_graph(db_factory, recent_weight=recent_weight)


EVENT_PAIRS = [
    (kind, "client_interaction")
    for kind in ("impression_visible", "why_opened", "store_opened", "dismissed")
] + [
    (kind, "user_report")
    for kind in (
        "intended_play",
        "intended_buy",
        "intended_wishlist",
        "started_reported",
        "enjoyed_reported",
        "returned_reported",
        "bought_reported",
        "wishlisted_reported",
    )
]
DISMISSAL_REASONS = (
    "not_tonight",
    "not_interested",
    "wrong_subgenre",
    "wrong_combat_style",
    "too_old",
    "already_known",
    "already_played_elsewhere",
    "other",
)


async def insert_event(db_factory, kind, source, reason=None):
    from hyperion.models import RecommendationEvent

    generation, _, run, impression, _ = await seed_run_graph(db_factory)
    async with db_factory() as db, db.begin():
        event = RecommendationEvent(
            steam_id=101,
            auth_generation=generation,
            event_id=uuid4(),
            run_id=run,
            impression_id=impression,
            kind=kind,
            source=source,
            payload_hash="hash",
            scope="this_run" if kind == "dismissed" else None,
            reason=reason,
        )
        db.add(event)
        await db.flush()
    async with db_factory() as db:
        stored = (
            await db.execute(
                text("SELECT kind,source,reason FROM recommendation_events WHERE event_id=:id"),
                {"id": event.event_id},
            )
        ).one()
        assert tuple(stored) == (kind, source, reason)


@pytest.mark.parametrize("kind,source", EVENT_PAIRS)
async def test_migrated_event_accepts_every_canonical_kind_source(db_factory, kind, source):
    await insert_event(db_factory, kind, source)


@pytest.mark.parametrize("reason", DISMISSAL_REASONS)
async def test_migrated_event_accepts_every_dismissal_reason(db_factory, reason):
    await insert_event(db_factory, "dismissed", "client_interaction", reason)


@pytest.mark.parametrize(
    "kind,source,reason",
    [
        (kind, "user_report" if source == "client_interaction" else "client_interaction", None)
        for kind, source in EVENT_PAIRS
    ]
    + [
        ("invalid_kind", "user_report", None),
        ("started_reported", "invalid_source", None),
        ("dismissed", "client_interaction", "invalid_reason"),
        ("why_opened", "client_interaction", "not_tonight"),
    ],
)
async def test_migrated_event_rejects_invalid_values(db_factory, kind, source, reason):
    with pytest.raises(IntegrityError):
        await insert_event(db_factory, kind, source, reason)
