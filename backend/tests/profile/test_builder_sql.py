"""Builder SQL boundary against the required guarded disposable database."""

from datetime import UTC, datetime

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.builder import build_evidence_profile
from hyperion.profile.evidence import profile_evidence_out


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
