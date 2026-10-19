from datetime import UTC, datetime, timedelta

from hyperion.models.psn import PsnEvidence

NOW = datetime(2026, 10, 19, tzinfo=UTC)


def row(key, name, **changes):
    return PsnEvidence(
        kind="game",
        source_key=key,
        observed_at=NOW,
        data={
            "name": name,
            "category": "ps5_native_game",
            "playtime_seconds": 600,
            "lastPlayedDateTime": (NOW - timedelta(days=1)).isoformat(),
            **changes,
        },
    )


def test_unique_normalization_and_aliases_never_fuzzy_match_sequels_or_remakes():
    from hyperion.profile.connected import project_history

    rows = [
        row("a", "TEKKEN™Ⅷ"),
        row("b", "Horizon Zero Dawn™"),
        row("c", "The Last of Us Remastered"),
        row("d", "Tekken 6"),
        row("e", "Same Name"),
        row("f", "動画"),
        row("g", "Media", category="ps5_native_media_app"),
    ]
    result = project_history(
        rows,
        [
            (1, "Tekken VIII"),
            (1151640, "Horizon Zero Dawn Complete Edition"),
            (3, "The Last of Us Part I"),
            (4, "Same Name"),
            (5, "Same Name"),
            (6, ""),
            (7, "Media"),
        ],
    )
    assert {g.app_id for g in result.games} == {1, 1151640}
    assert result.matched_records == 2
    assert result.game_records == 6
    assert result.excluded_records == 1


def test_duplicate_platform_records_use_max_time_and_never_invent_recent_minutes():
    from hyperion.profile.connected import project_history

    result = project_history(
        [
            row("a", "Game", playtime_seconds=600),
            row("b", "Game", playtime_seconds=1200),
            row("c", "Game", playtime_seconds=None),
        ],
        [(1, "Game")],
    )
    game = result.games[0]
    assert game.playtime_minutes == 20
    assert game.last_played_at == NOW - timedelta(days=1)
    assert game.source_keys == ("a", "b", "c")


def test_missing_negative_and_future_dates_do_not_create_positive_recency():
    from hyperion.profile.connected import project_history

    result = project_history(
        [row("a", "Game", playtime_seconds=-1, lastPlayedDateTime="broken")], [(1, "Game")]
    )
    assert result.games[0].playtime_minutes == 0
    assert result.games[0].last_played_at is None
    assert result.games[0].recent_weight(NOW) == 0
    future = project_history(
        [row("b", "Game", lastPlayedDateTime=(NOW + timedelta(days=1)).isoformat())], [(1, "Game")]
    )
    assert future.games[0].recent_weight(NOW) == 0


def test_recency_filters_each_feed_even_when_sony_playtime_is_missing():
    from hyperion.models.owned_game import OwnedGame
    from hyperion.profile.connected import current_recent_sources, project_history
    from hyperion.profile.contracts import ProfileSourceContribution

    sources = (ProfileSourceContribution(1, 2, (), (), "a", 2),)
    steam = [OwnedGame(app_id=1, playtime_2weeks=60, updated_at=NOW - timedelta(days=2))]
    psn = project_history(
        [row("a", "A", playtime_seconds=None, lastPlayedDateTime=None), row("b", "B")],
        [(1, "A"), (2, "B")],
    )
    assert current_recent_sources(sources, steam, psn, NOW)[0].recent_weight == 0


def test_cached_source_recency_expires_at_each_boundary():
    from hyperion.profile.connected import current_recent_sources, project_history
    from hyperion.profile.contracts import ProfileSourceContribution

    observed = row("a", "A")
    observed.observed_at = NOW - timedelta(hours=24) + timedelta(minutes=1)
    played = row(
        "b", "B", lastPlayedDateTime=(NOW - timedelta(days=14) + timedelta(minutes=1)).isoformat()
    )
    psn = project_history([observed, played, row("c", "C")], [(1, "A"), (2, "B"), (3, "C")])
    sources = tuple(ProfileSourceContribution(i, 2, (), (), str(i), 2) for i in (1, 2, 3))
    assert all(s.recent_weight > 0 for s in current_recent_sources(sources, [], psn, NOW))
    later = current_recent_sources(sources, [], psn, NOW + timedelta(minutes=2))
    assert [s.recent_weight > 0 for s in later] == [False, False, True]


def test_same_named_until_dawn_original_is_not_the_pc_rebuild():
    from hyperion.profile.connected import project_history

    original = project_history(
        [row("a", "Until Dawn™", category="ps4_game")], [(2172010, "Until Dawn™")]
    )
    rebuilt = project_history(
        [row("b", "Until Dawn™", category="ps5_native_game")], [(2172010, "Until Dawn™")]
    )
    assert not original.games
    assert rebuilt.app_ids == frozenset({2172010})
