"""Builder SQL boundary against the required guarded disposable database."""

from datetime import UTC, datetime, timedelta

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.builder import build_evidence_profile
from hyperion.profile.evidence import profile_evidence_out


async def test_trajectory_loaders_are_account_fenced(db_session):
    from uuid import uuid4

    from hyperion.auth.models import User
    from hyperion.models.psn import PsnConnection, PsnEvidence
    from hyperion.models.recommendation_event import ActivityObservation
    from hyperion.profile.trajectory_sources import load_activity_rows, load_trophy_rows

    now = datetime(2026, 10, 15, tzinfo=UTC)
    users = [User(steam_id=1), User(steam_id=2)]
    db_session.add_all(users)
    db_session.add(CatalogGame(app_id=501, name="Synthetic 501", tags={"Action": 1}))
    await db_session.flush()
    generations = {u.steam_id: u.auth_generation for u in users}
    for steam_id, generation in generations.items():
        connection = PsnConnection(
            id=uuid4(), steam_id=steam_id, auth_generation=generation, credentials=b"synthetic"
        )
        db_session.add(connection)
        await db_session.flush()
        for kind in ("earning", "definition", "game"):
            db_session.add(
                PsnEvidence(
                    steam_id=steam_id,
                    auth_generation=generation,
                    connection_id=connection.id,
                    kind=kind,
                    source_key=f"trophy2:NPWR0000{steam_id}_00:1" if kind != "game" else "CUSA1",
                    data={"earned": True},
                    observed_at=now,
                )
            )
        db_session.add(
            ActivityObservation(
                steam_id=steam_id,
                auth_generation=generation,
                source_job_id=uuid4(),
                app_id=501,
                kind="playtime_increased",
                before_value=10,
                after_value=40,
                observed_at=now,
            )
        )
        if steam_id == 2:  # only player 2 gets a second close sync, hence a window
            db_session.add(
                ActivityObservation(
                    steam_id=2,
                    auth_generation=generation,
                    source_job_id=uuid4(),
                    app_id=501,
                    kind="playtime_increased",
                    before_value=40,
                    after_value=70,
                    observed_at=now + timedelta(hours=1),
                )
            )
    await db_session.flush()
    trophies = await load_trophy_rows(db_session, 1, generations[1])
    assert {r.kind for r in trophies} == {"earning", "definition"}
    assert all(r.steam_id == 1 for r in trophies) and len(trophies) == 2
    activity = await load_activity_rows(db_session, 1, generations[1])
    assert [r.steam_id for r in activity] == [1]
    assert await load_trophy_rows(db_session, 1, generations[2]) == ()
    assert await load_activity_rows(db_session, 2, generations[1]) == ()

    def windows(steam_id: int, profile) -> int:
        rows = {r["id"]: r for r in profile_evidence_out(profile, "sql-test")["observations"]}
        return rows["steam_play_windows"]["sample_size"]

    for steam_id, expected in ((1, 0), (2, 1)):
        result = await build_evidence_profile(
            db_session,
            steam_id,
            as_of=now + timedelta(days=1),
            declared_inputs=PreferencesOut(),
            expected_encoder_version=None,
            current_owned_app_ids=None,
        )
        assert windows(steam_id, result.profile) == expected


async def test_builder_queries_only_selected_player_and_all_supported_play_history(db_session):
    now = datetime(2026, 10, 15, tzinfo=UTC)
    for app in range(501, 512):
        db_session.add(
            CatalogGame(
                app_id=app, name=f"Synthetic {app}", tags={"RPG" if app == 511 else "Action": 1}
            )
        )
        db_session.add(
            OwnedGame(
                steam_id=1,
                app_id=app,
                playtime_forever=1200 - app,
                playtime_2weeks=10,
                updated_at=now,
            )
        )
    db_session.add(OwnedGame(steam_id=2, app_id=501, playtime_forever=99999))
    db_session.add(
        PlayerUnlock(
            steam_id=2,
            source="steam",
            source_game_key="501",
            api_name="private_other_player",
            achieved=True,
            unlock_time=now,
        )
    )
    await db_session.flush()
    result = await build_evidence_profile(
        db_session,
        1,
        as_of=now,
        declared_inputs=PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=frozenset({501, 511}),
    )
    assert result.profile.games_owned == 2
    assert len(result.source_contributions) == 11
    assert "RPG" in result.profile.genre_fingerprint
    assert result.profile.total_playtime_minutes == sum(1200 - app for app in range(501, 512))
    observations = {
        row["id"]: row for row in profile_evidence_out(result.profile, "sql-test")["observations"]
    }
    assert observations["achievement_unlock_ratio"]["value"] is None
    assert result.profile.taste_embedding == ()


async def test_achievement_only_history_retains_available_global_percentages(db_session):
    from hyperion.models.game_achievement_pct import GameAchievementPct

    now = datetime(2026, 10, 15, tzinfo=UTC)
    db_session.add(
        PlayerUnlock(
            steam_id=1,
            source="steam",
            source_game_key="900",
            api_name="rare",
            achieved=True,
            unlock_time=now,
            updated_at=now,
        )
    )
    db_session.add(GameAchievementPct(app_id=900, api_name="rare", percent=2.5, updated_at=now))
    await db_session.flush()
    result = await build_evidence_profile(
        db_session,
        1,
        as_of=now,
        declared_inputs=PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=frozenset(),
    )
    observations = {
        row["id"]: row for row in profile_evidence_out(result.profile, "sql-test")["observations"]
    }
    assert observations["rare_unlock_exposure"]["value"] == 2.5
