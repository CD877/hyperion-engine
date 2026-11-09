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


async def test_xbox_evidence_cites_igdb_joins_and_tagged_natives(db_session):
    from uuid import uuid4

    from hyperion.auth.models import User
    from hyperion.models.console_title_metadata import ConsoleTitleMetadata
    from hyperion.models.xbox import XboxConnection, XboxEvidence
    from hyperion.profile.builder import BUILDER_VERSION
    from hyperion.profile.xbox_history import xbox_title_key

    assert BUILDER_VERSION == "evidence-v1.5.5-playstation-igdb-catalog"
    now = datetime(2026, 11, 8, tzinfo=UTC)
    user = User(steam_id=1)
    db_session.add(user)
    db_session.add_all(
        [
            CatalogGame(app_id=1245620, name="ELDEN RING", tags={"RPG": 5}),
            CatalogGame(app_id=211420, name="DARK SOULS: Prepare To Die Edition", tags={"RPG": 5}),
            CatalogGame(app_id=1328670, name="Mass Effect Legendary Edition", tags={"RPG": 5}),
        ]
    )
    await db_session.flush()
    common = {"steam_id": 1, "auth_generation": user.auth_generation}
    connection = XboxConnection(**common, id=uuid4(), account_id="1", credentials=b"synthetic")
    db_session.add(connection)
    await db_session.flush()
    titles = ("ELDEN RING", "DARK SOULS", "Mass Effect 3", "Halo 3", "Gears of War 2", "Fable II")
    for index, name in enumerate(titles):
        db_session.add(
            XboxEvidence(
                **common,
                connection_id=connection.id,
                kind="title",
                source_key=str(index),
                data={"name": name, "title_type": "Game"},
                observed_at=now,
            )
        )
    for name, steam, tags in (
        ("DARK SOULS", [211420], ["RPG", "Fantasy"]),
        ("Mass Effect 3", [1328670], ["RPG", "Sci-fi"]),
        ("Halo 3", [], ["Shooter", "Sci-fi"]),
        ("Gears of War 2", [], ["Action", "Sci-fi"]),
        ("Fable II", [], ["RPG", "Fantasy"]),
    ):
        db_session.add(
            ConsoleTitleMetadata(
                platform_family="xbox",
                title_key=xbox_title_key(name),
                provider_name=name,
                resolution="matched",
                igdb_game_id=1,
                igdb_name=name,
                igdb_url="https://www.igdb.com/games/x",
                steam_app_ids=steam,
                tags=tags,
                checked_at=now,
            )
        )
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
    assert observations["xbox_catalog_matches"]["value"] == 3
    assert any(
        "cited IGDB record" in line for line in observations["xbox_catalog_matches"]["limitations"]
    )
    assert not any(
        "only on an exact name" in line
        for line in observations["xbox_catalog_matches"]["limitations"]
    )
    joined = observations["xbox_igdb_catalog_matches"]
    tagged = observations["xbox_tagged_native_titles"]
    assert (joined["value"], tagged["value"]) == (2, 3)
    for row in (joined, tagged):
        assert (row["source"], row["unit"], row["sample_size"]) == ("xbox_history", "games", 6)
        assert datetime.fromisoformat(row["observed_at"]) == now
    assert any("minimum weight" in line for line in tagged["limitations"])
    # Native tags count toward the fingerprint: Halo 3 is the only Shooter source.
    assert "Shooter" in result.profile.genre_fingerprint


async def test_new_xbox_refs_carry_the_xbox_observation_time_even_without_natives(db_session):
    from uuid import uuid4

    from hyperion.auth.models import User
    from hyperion.models.console_title_metadata import ConsoleTitleMetadata
    from hyperion.models.xbox import XboxConnection, XboxEvidence
    from hyperion.profile.xbox_history import xbox_title_key

    now = datetime(2026, 11, 8, tzinfo=UTC)
    user = User(steam_id=1)
    db_session.add(user)
    db_session.add_all(
        [
            CatalogGame(app_id=211420, name="DARK SOULS: Prepare To Die Edition", tags={"RPG": 5}),
            CatalogGame(app_id=1328670, name="Mass Effect Legendary Edition", tags={"RPG": 5}),
        ]
    )
    await db_session.flush()
    common = {"steam_id": 1, "auth_generation": user.auth_generation}
    connection = XboxConnection(**common, id=uuid4(), account_id="1", credentials=b"synthetic")
    db_session.add(connection)
    await db_session.flush()
    for index, (name, steam) in enumerate((("DARK SOULS", 211420), ("Mass Effect 3", 1328670))):
        db_session.add(
            XboxEvidence(
                **common,
                connection_id=connection.id,
                kind="title",
                source_key=str(index),
                data={"name": name, "title_type": "Game"},
                observed_at=now,
            )
        )
        db_session.add(
            ConsoleTitleMetadata(
                platform_family="xbox",
                title_key=xbox_title_key(name),
                provider_name=name,
                resolution="matched",
                igdb_game_id=1,
                igdb_name=name,
                igdb_url="https://www.igdb.com/games/x",
                steam_app_ids=[steam],
                tags=["RPG"],
                checked_at=now,
            )
        )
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
    # Every Xbox title joined, so there are no natives: the refs still need a time.
    assert observations["xbox_igdb_catalog_matches"]["value"] == 2
    assert observations["xbox_tagged_native_titles"]["value"] == 0
    for identifier in ("xbox_igdb_catalog_matches", "xbox_tagged_native_titles"):
        assert datetime.fromisoformat(observations[identifier]["observed_at"]) == now
