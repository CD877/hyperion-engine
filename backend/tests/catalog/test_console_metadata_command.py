"""The console-metadata operator command, against D0 SQL and a fake IGDB searcher.

Nothing here reaches IGDB: the searcher is a dict of canned candidate lists, so the tests
prove the collection rules, the acceptance rules as the command applies them, what is written
and when the catalog version moves.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select

from hyperion.catalog import console_metadata as command
from hyperion.catalog.console_metadata import (
    collect_native_titles,
    is_due,
    load_tag_vocabulary,
    refresh_console_metadata,
)
from hyperion.catalog.igdb import IGDBGameRecord
from hyperion.data_versions import get_catalog_version
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.profile.console_aliases import CONSOLE_ALIASES_VERSION
from hyperion.profile.xbox_history import xbox_title_key

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)
VOCABULARY = json.loads(
    (Path(__file__).parent / "fixtures" / "catalog_tag_vocabulary.json").read_text(encoding="utf-8")
)
GRAW = "Tom Clancy's Ghost Recon Advanced Warfighter"


def rec(
    game_id,
    name,
    *,
    alt=(),
    game_type=0,
    platforms=(12,),
    steam=(),
    genres=(),
    themes=(),
    perspectives=(),
    modes=(),
    keywords=(),
):
    return IGDBGameRecord(
        game_id,
        name,
        f"https://www.igdb.com/games/{game_id}",
        tuple(alt),
        game_type,
        tuple(platforms),
        2007,
        tuple(genres),
        tuple(themes),
        tuple(perspectives),
        tuple(modes),
        tuple(keywords),
        tuple(steam),
    )


class FakeSearcher:
    def __init__(self, responses):
        self.responses = responses
        self.calls: list[tuple[str, tuple[int, ...]]] = []

    async def search_games(self, name, *, platform_ids, limit=20):
        self.calls.append((name, tuple(platform_ids)))
        result = self.responses.get(name, [])
        if isinstance(result, Exception):
            raise result
        return list(result)


def responses():
    return {
        "Halo 3": [
            rec(
                1,
                "Halo 3",
                platforms=(12, 49),
                genres=["Shooter"],
                themes=["Science fiction"],
                perspectives=["First person"],
                modes=["Single player", "Co-operative"],
                keywords=["zombies"],
            )
        ],
        "DARK SOULS": [
            rec(
                2,
                "Dark Souls",
                alt=["DARK SOULS"],
                platforms=(9, 12, 6),
                steam=["211420", "not-a-number", "-5", "211420"],
                genres=["Role-playing (RPG)"],
                themes=["Fantasy"],
            )
        ],
        # The dashboard abbreviation finds a different game; the reviewed alias finds the real one.
        "TC's GRAW": [rec(99, GRAW + " 2")],
        GRAW: [rec(3, GRAW, genres=["Shooter"], themes=["Warfare"])],
        "Halo Waypoint": [rec(4, "Halo Waypoint", game_type=1, platforms=(49,))],
        "Prey": [rec(5, "Prey"), rec(6, "Prey", platforms=(49,))],
        "Resistance 3": [],
        "Dragon Age Origins": [
            rec(7, "Dragon Age: Origins", platforms=(9,), genres=["Role-playing (RPG)"])
        ],
    }


async def seed(factory, generations):
    async with factory.begin() as db:
        db.add_all(
            [
                CatalogGame(
                    app_id=1, name="Tag vocabulary fixture", tags={t: 1 for t in VOCABULARY}
                ),
                CatalogGame(
                    app_id=211420, name="DARK SOULS: Prepare To Die Edition", tags={"RPG": 1}
                ),
                CatalogGame(app_id=1245620, name="ELDEN RING", tags={"RPG": 1}),
            ]
        )
        common = {"steam_id": 101, "auth_generation": generations[101]}
        first = XboxConnection(**common, id=uuid4(), account_id="1", credentials=b"synthetic")
        second = XboxConnection(**common, id=uuid4(), account_id="2", credentials=b"synthetic")
        psn = PsnConnection(**common, id=uuid4(), account_id="101", credentials=b"synthetic")
        db.add_all([first, second, psn])
        await db.flush()
        xbox_titles = [
            (first, "a1", "ELDEN RING", "Game", "Xbox360"),  # joins by exact name: never asked
            (first, "a2", "Halo 3", "Game", "Xbox360"),
            (first, "a3", "DARK SOULS", "Game", "Xbox360"),
            (first, "a4", "TC's GRAW", "Game", "Xbox360"),
            (first, "a5", "Halo Waypoint", "Game", "Durango"),
            (first, "a6", "Prey", "Game", "Xbox360"),
            (first, "a7", "Netflix", "App", "Durango"),
            (second, "b1", "Halo 3", "Game", "Durango"),  # same title, other identity and platform
        ]
        for connection, key, name, kind, platform in xbox_titles:
            db.add(
                XboxEvidence(
                    **common,
                    connection_id=connection.id,
                    kind="title",
                    source_key=key,
                    data={"name": name, "title_type": kind, "platform": platform},
                    observed_at=NOW,
                )
            )
        psn_games = [
            ("p1", "Bloodborne", "ps4_game"),  # reviewed registry: never asked
            ("p2", "Resistance 3", "ps4_game"),
            ("p3", "Video Player", "ps5_native_media_app"),
            ("p4", "Horizon Zero Dawn", "ps4_game"),  # edition alias join: never asked
            ("p5", "ELDEN RING", "ps5_native_game"),  # exact catalog join: never asked
        ]
        for key, name, category in psn_games:
            db.add(
                PsnEvidence(
                    **common,
                    connection_id=psn.id,
                    kind="game",
                    source_key=key,
                    data={"name": name, "category": category},
                    observed_at=NOW,
                )
            )
        db.add(
            PsnEvidence(
                **common,
                connection_id=psn.id,
                kind="title",
                source_key="NPWR1_00",
                data={"trophyTitleName": "Dragon Age Origins", "trophyTitlePlatform": "PS3,PSVITA"},
                observed_at=NOW,
            )
        )


async def run(factory, searcher, **options):
    settings = {
        "dry_run": False,
        "refresh": False,
        "platform_family": "xbox",
        "limit": None,
        "now": NOW,
    }
    settings.update(options)
    return await refresh_console_metadata(factory, searcher, **settings)


async def rows(factory):
    async with factory() as db:
        found = (await db.scalars(select(ConsoleTitleMetadata))).all()
    return {row.title_key: row for row in found}


async def generation(factory) -> int:
    async with factory() as db:
        return int(await get_catalog_version(db))


async def test_collects_only_titles_that_stay_native_with_union_platforms(
    db_factory, account_generations
):
    await seed(db_factory, account_generations)
    async with db_factory() as db:
        natives = await collect_native_titles(db)
    found = {
        (n.platform_family, n.title_key): (n.provider_name, n.platform_values) for n in natives
    }
    assert found == {
        ("xbox", xbox_title_key("DARK SOULS")): ("DARK SOULS", ("Xbox360",)),
        ("xbox", xbox_title_key("TC's GRAW")): ("TC's GRAW", ("Xbox360",)),
        ("xbox", xbox_title_key("Halo 3")): ("Halo 3", ("Durango", "Xbox360")),
        ("xbox", xbox_title_key("Halo Waypoint")): ("Halo Waypoint", ("Durango",)),
        ("xbox", xbox_title_key("Prey")): ("Prey", ("Xbox360",)),
        ("playstation", "resistance3"): ("Resistance 3", ("ps4_game",)),
        ("playstation", "dragonageorigins"): ("Dragon Age Origins", ("PS3", "PSVITA")),
    }
    async with db_factory() as db:
        only_psn = await collect_native_titles(db, platform_family="playstation")
        only_xbox = await collect_native_titles(db, platform_family="xbox")
    assert {n.platform_family for n in only_psn} == {"playstation"} and len(only_psn) == 2
    assert {n.platform_family for n in only_xbox} == {"xbox"} and len(only_xbox) == 5


async def test_a_title_without_a_platform_value_asks_for_the_whole_family(
    db_factory, account_generations
):
    async with db_factory.begin() as db:
        db.add(CatalogGame(app_id=1, name="Tag vocabulary fixture", tags={"RPG": 1}))
        connection = XboxConnection(
            steam_id=101,
            auth_generation=account_generations[101],
            id=uuid4(),
            account_id="1",
            credentials=b"synthetic",
        )
        db.add(connection)
        await db.flush()
        db.add(
            XboxEvidence(
                steam_id=101,
                auth_generation=account_generations[101],
                connection_id=connection.id,
                kind="title",
                source_key="x",
                data={"name": "Mystery Game", "title_type": "Game"},
                observed_at=NOW,
            )
        )
    searcher = FakeSearcher({})
    await run(db_factory, searcher)
    assert searcher.calls == [("Mystery Game", (6, 11, 12, 49, 169))]


async def test_run_writes_rows_bumps_version_once_and_reports(db_factory, account_generations):
    await seed(db_factory, account_generations)
    before = await generation(db_factory)
    searcher = FakeSearcher(responses())
    result = await run(db_factory, searcher)

    assert (result.matched, result.aliased, result.ambiguous, result.no_match) == (2, 1, 1, 1)
    assert (result.considered, result.asked, result.changed) == (5, 5, 5)
    assert result.version_bumped and not result.dry_run
    assert await generation(db_factory) == before + 1

    assert searcher.calls == [
        ("DARK SOULS", (12,)),
        ("Halo 3", (12, 49)),
        ("Halo Waypoint", (49,)),
        ("Prey", (12,)),
        ("TC's GRAW", (12,)),
        (GRAW, (12,)),
    ]
    stored = await rows(db_factory)
    halo = stored[xbox_title_key("Halo 3")]
    assert (halo.resolution, halo.match_basis, halo.igdb_game_id) == ("matched", "igdb_name", 1)
    assert halo.igdb_name == "Halo 3" and halo.igdb_url == "https://www.igdb.com/games/1"
    assert halo.tags == ["Shooter", "Sci-fi", "First-Person", "Singleplayer", "Co-op", "Zombies"]
    assert halo.steam_app_ids == [] and halo.provider_platform_ids == [12, 49]
    assert halo.igdb_platforms == [12, 49] and halo.first_release_year == 2007
    assert halo.mapping_version == "igdb-tags-v1" and halo.alias_version == CONSOLE_ALIASES_VERSION
    assert halo.resolved_at == NOW and halo.checked_at == NOW and halo.provider_name == "Halo 3"
    assert halo.raw_attributes["genres"] == ["Shooter"] and halo.raw_attributes[
        "candidate_ids"
    ] == [1]

    souls = stored[xbox_title_key("DARK SOULS")]
    assert souls.resolution == "matched" and souls.steam_app_ids == [211420]
    assert souls.tags == ["RPG", "Fantasy"] and souls.igdb_game_type == 0

    graw = stored[xbox_title_key("TC's GRAW")]
    assert (graw.resolution, graw.match_basis) == ("aliased", "reviewed_alias")
    assert graw.igdb_name == GRAW and graw.provider_name == "TC's GRAW"
    assert graw.tags == ["Shooter", "War"]

    waypoint = stored[xbox_title_key("Halo Waypoint")]
    assert waypoint.resolution == "no_match" and waypoint.igdb_game_id is None
    assert waypoint.tags == [] and waypoint.igdb_url is None and waypoint.match_basis is None

    prey = stored[xbox_title_key("Prey")]
    assert prey.resolution == "ambiguous" and prey.igdb_game_id is None and prey.tags == []
    assert prey.raw_attributes["candidate_ids"] == [5, 6]

    assert len(result.lines) == 5
    assert all(line.count("\t") == 6 for line in result.lines)
    assert (
        "xbox\tHalo 3\tmatched\tigdb_name\tHalo 3\thttps://www.igdb.com/games/1\t"
        "Shooter, Sci-fi, First-Person, Singleplayer, Co-op, Zombies"
    ) in result.lines
    assert "xbox\tHalo Waypoint\tno_match\t-\t-\t-\t" in result.lines


async def test_dry_run_writes_nothing_and_bumps_nothing(db_factory, account_generations):
    await seed(db_factory, account_generations)
    before = await generation(db_factory)
    result = await run(db_factory, FakeSearcher(responses()), dry_run=True)
    assert result.dry_run and not result.version_bumped
    assert (result.asked, result.changed, len(result.lines)) == (5, 5, 5)
    assert await rows(db_factory) == {}
    assert await generation(db_factory) == before


async def test_second_run_asks_only_due_rows_and_refresh_reasks_identified(
    db_factory, account_generations
):
    await seed(db_factory, account_generations)
    await run(db_factory, FakeSearcher(responses()))
    before = await generation(db_factory)

    quiet = FakeSearcher(responses())
    again = await run(db_factory, quiet)
    assert (again.asked, again.changed, again.version_bumped) == (0, 0, False)
    assert quiet.calls == [] and await generation(db_factory) == before

    # An unresolved row older than 30 days is asked again; an unchanged answer moves only
    # checked_at, so nothing is rewritten and the version stays.
    async with db_factory.begin() as db:
        waypoint = await db.get(ConsoleTitleMetadata, ("xbox", xbox_title_key("Halo Waypoint")))
        waypoint.checked_at = NOW - timedelta(days=31)
    later = NOW + timedelta(days=1)
    stale = await run(db_factory, FakeSearcher(responses()), now=later)
    assert (stale.asked, stale.changed, stale.version_bumped) == (1, 0, False)
    stored = await rows(db_factory)
    waypoint = stored[xbox_title_key("Halo Waypoint")]
    assert waypoint.checked_at == later and waypoint.resolved_at == NOW
    assert await generation(db_factory) == before

    # --refresh asks everything; an alias IGDB no longer confirms must not keep an old
    # `aliased` row alive.
    drifted = responses()
    drifted[GRAW] = []
    refreshed_at = NOW + timedelta(days=2)
    refreshed = await run(db_factory, FakeSearcher(drifted), refresh=True, now=refreshed_at)
    assert refreshed.asked == 5 and refreshed.changed == 1 and refreshed.version_bumped
    stored = await rows(db_factory)
    graw = stored[xbox_title_key("TC's GRAW")]
    assert (graw.resolution, graw.match_basis, graw.igdb_name, graw.tags) == (
        "no_match",
        None,
        None,
        [],
    )
    assert graw.resolved_at == refreshed_at
    assert stored[xbox_title_key("Halo 3")].resolved_at == NOW
    assert stored[xbox_title_key("Halo 3")].checked_at == refreshed_at
    assert await generation(db_factory) == before + 1


async def test_alias_version_change_makes_unresolved_rows_due(
    db_factory, account_generations, monkeypatch
):
    await seed(db_factory, account_generations)
    await run(db_factory, FakeSearcher(responses()))
    before = await generation(db_factory)
    monkeypatch.setattr(command, "CONSOLE_ALIASES_VERSION", "0123456789ab")
    searcher = FakeSearcher(responses())
    result = await run(db_factory, searcher)
    # Only the ambiguous and no_match rows: identified rows are stable until --refresh.
    assert result.asked == 2
    assert {name for name, _ in searcher.calls} == {"Halo Waypoint", "Prey"}
    # Re-recording the alias version changes nothing the profile reads: no new bump.
    assert result.changed == 0 and not result.version_bumped
    assert await generation(db_factory) == before
    assert (await rows(db_factory))[xbox_title_key("Prey")].alias_version == "0123456789ab"
    third = await run(db_factory, FakeSearcher(responses()))
    assert third.asked == 0


async def test_consecutive_search_failures_stop_the_run_without_writing(
    db_factory, account_generations, monkeypatch
):
    await seed(db_factory, account_generations)
    monkeypatch.setattr(command, "MAX_CONSECUTIVE_FAILURES", 2)
    before = await generation(db_factory)
    failing = {name: RuntimeError("down") for name in responses()}
    searcher = FakeSearcher(failing)
    result = await run(db_factory, searcher)
    assert len(searcher.calls) == 2 and result.asked == 0 and not result.version_bumped
    assert result.lines == ("ABORTED\t2 consecutive IGDB search failures",)
    assert await rows(db_factory) == {} and await generation(db_factory) == before


async def test_a_success_resets_the_failure_count_and_failed_titles_stay_due(
    db_factory, account_generations, monkeypatch
):
    await seed(db_factory, account_generations)
    monkeypatch.setattr(command, "MAX_CONSECUTIVE_FAILURES", 2)
    flaky = responses()
    flaky["DARK SOULS"] = RuntimeError("timeout")
    flaky["Halo Waypoint"] = RuntimeError("timeout")
    result = await run(db_factory, FakeSearcher(flaky))
    assert result.asked == 3 and not any(line.startswith("ABORTED") for line in result.lines)
    stored = await rows(db_factory)
    assert (
        xbox_title_key("DARK SOULS") not in stored and xbox_title_key("Halo Waypoint") not in stored
    )
    followup = await run(db_factory, FakeSearcher(responses()))
    assert followup.asked == 2


async def test_limit_counts_titles_asked_and_platform_filter_narrows_the_run(
    db_factory, account_generations
):
    await seed(db_factory, account_generations)
    limited = FakeSearcher(responses())
    result = await run(db_factory, limited, limit=2)
    assert result.asked == 2 and result.considered == 5 and len(await rows(db_factory)) == 2

    searcher = FakeSearcher(responses())
    psn = await run(db_factory, searcher, platform_family="playstation")
    assert psn.asked == 2
    assert searcher.calls == [("Dragon Age Origins", (9, 46)), ("Resistance 3", (48,))]
    stored = await rows(db_factory)
    assert stored["dragonageorigins"].resolution == "matched"
    assert stored["dragonageorigins"].provider_platform_ids == [9, 46]
    assert stored["resistance3"].resolution == "no_match"
    assert stored["dragonageorigins"].platform_family == "playstation"


@pytest.mark.parametrize(
    ("resolution", "age_days", "alias_version", "refresh", "due"),
    [
        ("matched", 400, CONSOLE_ALIASES_VERSION, False, False),
        ("aliased", 400, "other", False, False),
        ("matched", 0, CONSOLE_ALIASES_VERSION, True, True),
        ("no_match", 5, CONSOLE_ALIASES_VERSION, False, False),
        ("no_match", 31, CONSOLE_ALIASES_VERSION, False, True),
        ("ambiguous", 5, "other", False, True),
    ],
)
def test_is_due_rules(resolution, age_days, alias_version, refresh, due):
    row = ConsoleTitleMetadata(
        platform_family="xbox",
        title_key="k",
        provider_name="K",
        resolution=resolution,
        alias_version=alias_version,
        checked_at=NOW - timedelta(days=age_days),
    )
    assert is_due(row, now=NOW, alias_version=CONSOLE_ALIASES_VERSION, refresh=refresh) is due
    assert is_due(None, now=NOW, alias_version=CONSOLE_ALIASES_VERSION, refresh=False) is True


async def test_tag_vocabulary_is_the_distinct_keys_on_catalog_rows(db_factory):
    async with db_factory.begin() as db:
        db.add_all(
            [
                CatalogGame(app_id=1, name="One", tags={"RPG": 5, "Co-op": 1}),
                CatalogGame(app_id=2, name="Two", tags={"RPG": 2, "Sci-fi": 1}),
                CatalogGame(app_id=3, name="Three", tags={}),
            ]
        )
    async with db_factory() as db:
        assert await load_tag_vocabulary(db) == frozenset({"RPG", "Co-op", "Sci-fi"})


def test_cli_parser_takes_the_documented_flags():
    from hyperion.catalog.__main__ import _build_parser

    args = _build_parser().parse_args(
        ["console-metadata", "--dry-run", "--refresh", "--platform", "xbox", "--limit", "3"]
    )
    assert (args.command, args.dry_run, args.refresh, args.platform, args.limit) == (
        "console-metadata",
        True,
        True,
        "xbox",
        3,
    )
    defaults = _build_parser().parse_args(["console-metadata"])
    assert (defaults.dry_run, defaults.refresh, defaults.platform, defaults.limit) == (
        False,
        False,
        None,
        None,
    )


class _Credentials:
    def __init__(self, value):
        self.value = value

    def get_secret_value(self):
        return self.value


def _settings(client_id, client_secret):
    from types import SimpleNamespace

    return SimpleNamespace(
        igdb_client_id=_Credentials(client_id), igdb_client_secret=_Credentials(client_secret)
    )


async def test_cli_without_credentials_exits_2_before_any_work(monkeypatch):
    from hyperion.catalog import __main__ as cli

    monkeypatch.setattr(cli, "get_settings", lambda: _settings("", ""))
    args = cli._build_parser().parse_args(["console-metadata"])
    with pytest.raises(SystemExit) as stopped:
        await cli._run_console_metadata(args)
    assert stopped.value.code == 2


async def test_cli_prints_every_line_then_a_json_summary(
    db_factory, account_generations, monkeypatch, capsys
):
    from hyperion.catalog import __main__ as cli
    from hyperion.catalog import igdb

    await seed(db_factory, account_generations)

    class FakeClient(FakeSearcher):
        def __init__(self, client_id, client_secret):
            super().__init__(responses())

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    async def no_dispose():
        return None

    monkeypatch.setattr(cli, "get_settings", lambda: _settings("id", "secret"))
    monkeypatch.setattr(cli, "get_sessionmaker", lambda: db_factory)
    monkeypatch.setattr(cli, "dispose_engine", no_dispose)
    monkeypatch.setattr(igdb, "IGDBClient", FakeClient)
    args = cli._build_parser().parse_args(["console-metadata", "--dry-run", "--platform", "xbox"])
    await cli._run_console_metadata(args)
    printed = capsys.readouterr().out.strip().splitlines()
    summary = json.loads(printed[-1])
    assert len(printed) == 6 and all(line.count("\t") == 6 for line in printed[:-1])
    assert summary["asked"] == 5 and summary["dry_run"] is True and "lines" not in summary
    assert "secret" not in "\n".join(printed)
    assert await rows(db_factory) == {}


async def test_a_trophy_only_title_is_collected_even_when_its_name_has_one_catalog_hit(
    db_factory, account_generations
):
    # project_history never joins a trophy-only title by name, so it stays native; only
    # reviewed metadata, a reviewed catalog entry or an edition alias take it out.
    async with db_factory.begin() as db:
        db.add(CatalogGame(app_id=5555, name="Resistance 3", tags={"Shooter": 1}))
        psn = PsnConnection(
            steam_id=101,
            auth_generation=account_generations[101],
            id=uuid4(),
            account_id="101",
            credentials=b"synthetic",
        )
        db.add(psn)
        await db.flush()
        for key, name, platform in (
            ("t1", "Resistance 3", "PS3"),
            ("t2", "Bloodborne", "PS4"),
            ("t3", "Horizon Zero Dawn", "PS4"),
        ):
            db.add(
                PsnEvidence(
                    steam_id=101,
                    auth_generation=account_generations[101],
                    connection_id=psn.id,
                    kind="title",
                    source_key=key,
                    data={"trophyTitleName": name, "trophyTitlePlatform": platform},
                    observed_at=NOW,
                )
            )
    async with db_factory() as db:
        natives = await collect_native_titles(db, platform_family="playstation")
    assert [(n.title_key, n.provider_name, n.platform_values) for n in natives] == [
        ("resistance3", "Resistance 3", ("PS3",))
    ]


async def test_limit_counts_failed_attempts_too(db_factory, account_generations):
    await seed(db_factory, account_generations)
    flaky = responses()
    flaky["DARK SOULS"] = RuntimeError("down")
    searcher = FakeSearcher(flaky)
    result = await run(db_factory, searcher, limit=2)
    assert [name for name, _ in searcher.calls] == ["DARK SOULS", "Halo 3"]
    assert result.asked == 1 and not any(line.startswith("ABORTED") for line in result.lines)

    down = FakeSearcher({name: RuntimeError("down") for name in responses()})
    result = await run(db_factory, down, limit=3)
    assert len(down.calls) == 3 and result.asked == 0


async def test_run_builds_the_keyword_map_once(db_factory, account_generations, monkeypatch):
    await seed(db_factory, account_generations)
    calls = []
    real = command.keyword_vocabulary

    def counting(vocabulary):
        calls.append(1)
        return real(vocabulary)

    monkeypatch.setattr(command, "keyword_vocabulary", counting)
    result = await run(db_factory, FakeSearcher(responses()))
    assert result.asked == 5 and len(calls) == 1
    # The shared map still maps keywords: Halo 3's "zombies" keyword became a tag.
    assert "Zombies" in (await rows(db_factory))[xbox_title_key("Halo 3")].tags


def test_the_command_uses_the_public_edition_alias_accessor():
    from hyperion.profile import connected

    assert command.edition_alias_keys is connected.edition_alias_keys
    assert not hasattr(command, "PSN_EDITION_ALIASES")
