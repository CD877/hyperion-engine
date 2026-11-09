"""The playstation-catalog operator command: one transaction, one catalog-version bump.

Against D0 SQL with a fake IGDB client and a fake encoder; nothing reaches the network.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from hyperion.catalog import encoder
from hyperion.catalog import playstation_igdb as module
from hyperion.catalog.playstation import native_catalog_key
from hyperion.catalog.playstation_igdb import (
    PlaystationCatalogResult,
    native_catalog_id,
    refresh_playstation_catalog,
)
from hyperion.data_versions import get_catalog_version
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from tests.catalog.playstation_igdb_fakes import FakeIGDB, rec
from tests.catalog.test_playstation_igdb_native import RICH, VOCABULARY
from tests.recommender.test_channels import V1

NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)
PC, PS4, PS5 = 6, 48, 167


@pytest.fixture(autouse=True)
def fake_encoder(monkeypatch):
    class Encoder:
        def encode(self, texts, **kwargs):
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())


def native(game_id, name, **extra):
    return rec(game_id, name, platforms=extra.pop("platforms", (PS4,)), **{**RICH, **extra})


async def seed(factory, steam=()):
    async with factory.begin() as session:
        # A native-looking id keeps the vocabulary row out of the flag pass's candidates.
        session.add(
            CatalogGame(app_id=-999, name="Tag vocabulary fixture", tags={t: 1 for t in VOCABULARY})
        )
        for app_id, name in steam:
            session.add(CatalogGame(app_id=app_id, name=name, tags={"RPG": 1}))


async def version(factory) -> int:
    async with factory() as session:
        return int(await get_catalog_version(session))


async def snapshot(factory):
    async with factory() as session:
        games = {
            g.app_id: (g.name, g.platforms, g.metadata_status, g.updated_at)
            for g in await session.scalars(select(CatalogGame))
        }
        prov = {
            p.app_id: (p.resolution, p.added_platforms, p.checked_at)
            for p in await session.scalars(select(CatalogIgdbPlatform))
        }
        return games, prov


def world():
    """One PS-only game for the native pass and two Steam rows for the flag pass."""
    return FakeIGDB(
        walk=[native(100, "Stardust Odyssey", platforms=(PS4, PS5))],
        claims={
            620: (rec(5, "Portal Two", platforms=(PC, PS4)),),
            730: (rec(6, "Counter Strike", platforms=(PC,)),),
        },
    )


async def run(factory, client, **kwargs):
    kwargs.setdefault("now", NOW)
    return await refresh_playstation_catalog(factory, client, **kwargs)


async def test_a_full_run_changes_rows_and_bumps_the_version_exactly_once(db_factory):
    await seed(db_factory, [(620, "Portal Two"), (730, "Counter Strike")])
    before = await version(db_factory)

    result = await run(db_factory, world())

    assert isinstance(result, PlaystationCatalogResult)
    assert result.bumped and not result.dry_run and result.changed == 2
    assert result.native.counts == {"published": 1} and result.flags.counts == {
        "flagged": 1,
        "not_on_playstation": 1,
    }
    assert await version(db_factory) == before + 1
    async with db_factory() as session:
        native_row = await session.get(CatalogGame, native_catalog_key(native_catalog_id(100)))
        steam = await session.get(CatalogGame, 620)
    assert native_row.platforms == ["PS4", "PS5"] and steam.platforms == ["PC", "PS4"]


async def test_dry_run_reports_everything_and_writes_nothing(db_factory):
    await seed(db_factory, [(620, "Portal Two"), (730, "Counter Strike")])
    games_before, prov_before = await snapshot(db_factory)
    before = await version(db_factory)

    result = await run(db_factory, world(), dry_run=True)

    assert result.dry_run and not result.bumped and result.changed == 2
    assert result.native.counts == {"published": 1} and result.flags.counts["flagged"] == 1
    assert await snapshot(db_factory) == (games_before, prov_before)
    assert await version(db_factory) == before


async def test_rerun_with_nothing_due_is_a_no_op(db_factory):
    await seed(db_factory, [(620, "Portal Two"), (730, "Counter Strike")])
    client = world()
    await run(db_factory, client)
    games, prov = await snapshot(db_factory)
    before = await version(db_factory)
    lookups = len(client.lookups)

    again = await run(db_factory, client, now=NOW + timedelta(days=1))

    assert again.changed == 0 and not again.bumped
    assert len(client.lookups) == lookups  # no Steam row was due, so none was asked
    games_after, prov_after = await snapshot(db_factory)
    assert games_after == games  # no catalog row touched, not even updated_at
    assert {k: v[:2] for k, v in prov_after.items()} == {k: v[:2] for k, v in prov.items()}
    assert await version(db_factory) == before


async def test_failure_mid_run_rolls_back_everything(db_factory, monkeypatch):
    await seed(db_factory, [(620, "A"), (730, "B"), (740, "C"), (750, "D")])
    games_before, prov_before = await snapshot(db_factory)
    before = await version(db_factory)
    monkeypatch.setattr(module, "FLAG_BATCH", 1)

    def fail_on_third(call: int) -> None:
        if call == 3:
            raise RuntimeError("IGDB went away")

    client = FakeIGDB(
        walk=[native(100, "Stardust Odyssey")],
        claims={620: (rec(5, platforms=(PC, PS4)),), 730: (rec(6, platforms=(PC, PS4)),)},
        on_lookup=fail_on_third,
    )

    with pytest.raises(RuntimeError, match="went away"):
        await run(db_factory, client)

    assert len(client.lookups) == 3
    assert await snapshot(db_factory) == (games_before, prov_before)  # no native row, no labels
    assert await version(db_factory) == before
    async with db_factory() as session:
        assert await session.scalar(select(func.count()).select_from(CatalogIgdbPlatform)) == 0


async def test_a_native_row_withdrawn_as_now_on_steam_lets_its_steam_row_flag_in_the_same_run(
    db_factory,
):
    await seed(db_factory)
    await run(db_factory, FakeIGDB(walk=[native(5, "Portal Two")]))
    async with db_factory() as session:
        row = await session.get(CatalogGame, native_catalog_key(native_catalog_id(5)))
        assert row.metadata_status == "ready" and row.platforms == ["PS4"]
    await seed_steam(db_factory, 620, "Portal Two Steam")
    # IGDB now lists a Steam release for game 5, and Steam app 620 claims it.
    on_steam = native(5, "Portal Two", steam=("620",), platforms=(PC, PS4))
    client = FakeIGDB(walk=[on_steam], claims={620: (on_steam,)}, games=[on_steam])

    result = await run(db_factory, client, now=NOW + timedelta(days=1))

    assert result.native.counts == {"on_steam": 1, "withdrawn": 1}
    assert result.flags.counts == {"flagged": 1}
    async with db_factory() as session:
        native_row = await session.get(CatalogGame, native_catalog_key(native_catalog_id(5)))
        steam = await session.get(CatalogGame, 620)
        in_scope = (
            await session.scalars(
                select(CatalogGame.app_id)
                .where(CatalogGame.platforms.contains(["PS4"]))
                .where(CatalogGame.metadata_status != "withdrawn")
            )
        ).all()
    assert native_row.metadata_status == "withdrawn" and steam.platforms == ["PC", "PS4"]
    assert in_scope == [620]  # one row for the game in the PlayStation scope, never both


async def seed_steam(factory, app_id, name):
    async with factory.begin() as session:
        session.add(CatalogGame(app_id=app_id, name=name, tags={"RPG": 1}))


async def test_part_flags_never_calls_the_walk_and_part_native_never_asks_steam(db_factory):
    await seed(db_factory, [(620, "Portal Two")])
    flags_only = world()
    flags = await run(db_factory, flags_only, part="flags")
    assert flags.native is None and flags.flags is not None
    assert flags_only.walks == [] and flags_only.lookups == [[620]]

    await seed_steam(db_factory, 730, "Counter Strike")
    native_only = world()
    native = await run(db_factory, native_only, part="native")
    assert native.flags is None and native.native is not None
    assert len(native_only.walks) == 2 and native_only.lookups == []


async def test_limit_and_min_ratings_reach_the_passes(db_factory):
    await seed(db_factory, [(620, "A"), (730, "B")])
    client = FakeIGDB(
        walk=[native(100, "Low Rated", ratings=3), native(101, "High Rated", ratings=50)]
    )
    result = await run(db_factory, client, min_ratings=20, limit=1)
    assert result.native.counts == {"published": 1}
    assert client.walks[1][0] == 20
    assert client.lookups == [[620]]


def test_result_serialises_to_plain_json():
    from hyperion.catalog.playstation_igdb import PartResult

    result = PlaystationCatalogResult(
        native=PartResult({"published": 1}, {"published": ["X"]}, 1),
        flags=None,
        changed=1,
        bumped=True,
        dry_run=False,
    )
    payload = result.to_json()
    assert payload == {
        "native": {"counts": {"published": 1}, "examples": {"published": ["X"]}, "changed": 1},
        "flags": None,
        "changed": 1,
        "bumped": True,
        "dry_run": False,
    }
    assert json.loads(json.dumps(payload)) == payload


def test_cli_lists_the_options_and_rejects_a_bad_part():
    from hyperion.catalog.__main__ import _build_parser

    parser = _build_parser()
    args = parser.parse_args(["playstation-catalog"])
    assert (args.part, args.min_ratings, args.limit) == ("all", 10, None)
    assert not args.dry_run and not args.refresh
    args = parser.parse_args(
        [
            "playstation-catalog",
            "--dry-run",
            "--refresh",
            "--part",
            "flags",
            "--min-ratings",
            "5",
            "--limit",
            "7",
        ]
    )
    assert (args.part, args.min_ratings, args.limit) == ("flags", 5, 7)
    assert args.dry_run and args.refresh
    with pytest.raises(SystemExit):
        parser.parse_args(["playstation-catalog", "--part", "everything"])
    with pytest.raises(SystemExit):
        parser.parse_args(["playstation-catalog", "--min-ratings", "-1"])
    help_text = subprocess.run(
        [sys.executable, "-m", "hyperion.catalog", "playstation-catalog", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_text.returncode == 0
    for option in ("--dry-run", "--refresh", "--part", "--min-ratings", "--limit"):
        assert option in help_text.stdout
