"""Adapters from provider evidence rows to trajectory inputs; no DB, no encoder."""

from datetime import UTC, datetime, timedelta

from hyperion.models.psn import PsnEvidence
from hyperion.models.recommendation_event import ActivityObservation
from hyperion.profile.connected import ConnectedGame, ConnectedHistory, ConnectedProjection
from hyperion.profile.playstation_trophies import TrophyTitleClassification
from hyperion.profile.trajectory_sources import (
    psn_unlock_events,
    steam_play_windows,
    trophy_game_keys,
)

NOW = datetime(2026, 10, 19, tzinfo=UTC)
H = timedelta(hours=1)


def psn(kind, key, **data):
    return PsnEvidence(kind=kind, source_key=key, observed_at=NOW, data=data)


def projection():
    history = ConnectedHistory(games=(ConnectedGame(357190, 13600.0, NOW, NOW, ("CUSA01234_00",)),))
    trophies = TrophyTitleClassification((), {"trophy2:NPWR00001_00": (("CUSA01234_00", True),)})
    return ConnectedProjection(history=history, trophies=trophies)


def test_title_maps_to_catalog_app_key():
    assert trophy_game_keys(projection()) == {"trophy2:NPWR00001_00": "app:357190"}


def test_earned_trophies_become_labelled_events_and_unmapped_are_counted():
    rows = [
        psn(
            "definition",
            "trophy2:NPWR00001_00:1",
            title_key="trophy2:NPWR00001_00",
            trophyName="Indestructible",
            trophyDetail="Get a 5-game win streak in Ranked Match.",
            trophyType="silver",
            trophyHidden=False,
        ),
        psn(
            "earning",
            "trophy2:NPWR00001_00:1",
            title_key="trophy2:NPWR00001_00",
            earned=True,
            earnedDateTime="2017-10-07T20:11:00Z",
            trophyEarnedRate="7.8",
            trophyType="silver",
        ),
        psn(
            "earning",
            "trophy2:NPWR00001_00:2",
            title_key="trophy2:NPWR00001_00",
            earned=False,
            trophyEarnedRate="55.0",
            trophyType="bronze",
        ),
        psn(
            "earning",
            "trophy2:NPWR09999_00:1",
            title_key="trophy2:NPWR09999_00",
            earned=True,
            earnedDateTime="2018-01-01T00:00:00Z",
            trophyEarnedRate="1.0",
            trophyType="gold",
        ),
    ]
    events, defined, defined_labels, unmapped = psn_unlock_events(
        rows, {"trophy2:NPWR00001_00": "app:357190"}
    )
    assert len(events) == 1
    assert events[0].labels == ("online-competitive",) and events[0].rarity_pct == 7.8
    assert events[0].at == datetime(2017, 10, 7, 20, 11, tzinfo=UTC)
    assert len(defined) == 2 and defined_labels == {"app:357190": {"online-competitive": 1}}
    assert unmapped == 1


def test_windows_skip_long_gaps_and_report_history_days():
    def obs(app, at, before, after):
        return ActivityObservation(
            steam_id=1,
            app_id=app,
            kind="playtime_increased",
            before_value=before,
            after_value=after,
            observed_at=at,
        )

    rows = [
        obs(1, NOW - 40 * timedelta(days=1), 0, 10000),
        obs(1, NOW - 2 * H, 10000, 10030),
        obs(1, NOW, 10030, 10090),
        obs(2, NOW - H, 5, 5),
    ]
    windows, days = steam_play_windows(rows)
    assert windows == ((NOW - 2 * H, NOW, 60),)
    assert days == 40


def test_simultaneous_steam_unlocks_keep_distinct_entries():
    from hyperion.models.player_unlock import PlayerUnlock
    from hyperion.profile.trajectory import valid_events
    from hyperion.profile.trajectory_sources import steam_unlock_events

    rows = [
        PlayerUnlock(
            steam_id=1,
            source="steam",
            source_game_key="8930",
            api_name=name,
            achieved=True,
            unlock_time=NOW,
            updated_at=NOW,
        )
        for name in ("A", "B", "C")
    ]
    events, _defined = steam_unlock_events(rows, [])
    assert [e.entry for e in events] == ["A", "B", "C"]
    assert len(valid_events(events, NOW)[0]) == 3
