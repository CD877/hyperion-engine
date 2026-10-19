"""Imported PSN records get stable account-scoped identities and live annotations."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select
from tests.psn.test_service import link

from hyperion.catalog.identities import (
    assign_catalog_identities,
    format_release_id,
    identities_for_app_ids,
)
from hyperion.config import get_settings
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_identity import HyperionRelease
from hyperion.models.psn import PsnEvidence, PsnSourceIdentity
from hyperion.psn.service import disconnect, evidence_page, status
from hyperion.psn.worker import run_one

SEKIRO = "playstation:sekiro-shadows-die-twice"
IDENTITY_FIELDS = {
    "identity_status",
    "hyperion_game_id",
    "hyperion_release_id",
    "hyperion_source_id",
    "uncertain_hyperion_game_ids",
}


@pytest.fixture(autouse=True)
def encryption(monkeypatch):
    monkeypatch.setattr(get_settings(), "psn_token_key", SecretStr(Fernet.generate_key().decode()))


class Library:
    def __init__(self, obscure_name="Obscure Indie"):
        self.games = [
            {
                "titleId": "CUSA13801_00",
                "name": "Sekiro™: Shadows Die Twice",
                "category": "ps4_game",
                "playDuration": "PT2H",
            },
            {
                "titleId": "CUSA77777_00",
                "name": obscure_name,
                "category": "ps4_game",
                "playDuration": "PT1H",
            },
            {
                "titleId": "CUSA00001_00",
                "name": "Video Service",
                "category": "ps4_videoservice_web_app",
                "playDuration": "PT9H",
            },
        ]

    async def get(self, token, path, **params):
        if "/gamelist/" in path:
            return {"titles": self.games, "totalItemCount": len(self.games)}
        if path.endswith("trophyTitles"):
            return {
                "trophyTitles": [
                    {
                        "npCommunicationId": "NPWR00003_00",
                        "npServiceName": "trophy",
                        "trophyTitleName": "Sekiro: Shadows Die Twice",
                        "trophyTitlePlatform": "PS4",
                        "earnedTrophies": {"gold": 1},
                    }
                ],
                "totalItemCount": 1,
            }
        if "/users/" in path:
            return {
                "trophies": [
                    {"trophyId": 1, "earned": True, "earnedDateTime": "2026-10-18T01:00:00Z"}
                ],
                "totalItemCount": 1,
            }
        return {
            "trophies": [{"trophyId": 1, "trophyType": "gold", "trophyName": "Master"}],
            "totalItemCount": 1,
        }


async def drain(factory, provider, rounds=24):
    for i in range(rounds):
        await run_one(factory, provider, now=datetime.now(UTC) + timedelta(seconds=60 + 2 * i))


async def seed_catalog(factory):
    async with factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=814380,
                name="Sekiro: Shadows Die Twice - GOTY Edition",
                catalog_id="steam:814380",
                playstation_catalog_id=SEKIRO,
                platforms=["PC", "PS4"],
            )
        )
        await session.flush()
        await assign_catalog_identities(session)


async def source_ids(factory, owner):
    async with factory() as session:
        return {
            (row.source_kind, row.source_key): row.id
            for row in await session.scalars(
                select(PsnSourceIdentity).where(PsnSourceIdentity.steam_id == owner)
            )
        }


async def test_future_imports_mint_stable_identities_and_annotate_records(
    db_factory, account_sessions
):
    await seed_catalog(db_factory)
    await link(db_factory, account_sessions)
    await drain(db_factory, Library())
    first = await source_ids(db_factory, 101)
    # Played games and the trophy set get identities; the video app never does.
    assert set(first) == {
        ("game", "CUSA13801_00"),
        ("game", "CUSA77777_00"),
        ("title", "trophy:NPWR00003_00"),
    }
    async with db_factory() as session:
        identity = (await identities_for_app_ids(session, [814380]))[814380]
        ps4 = await session.scalar(
            select(HyperionRelease.id).where(
                HyperionRelease.catalog_app_id == 814380, HyperionRelease.platform == "PS4"
            )
        )
        result = await status(session, 101, account_sessions[101])
        raw = await session.scalar(
            select(PsnEvidence.data).where(PsnEvidence.source_key == "CUSA13801_00")
        )
    sekiro = next(g for g in result["games"] if g["source_key"] == "CUSA13801_00")
    assert {k: sekiro[k] for k in IDENTITY_FIELDS} == {
        "identity_status": "release",
        "hyperion_game_id": identity.hyperion_game_id,
        "hyperion_release_id": format_release_id(ps4),
        "hyperion_source_id": "hyp_s_" + str(first[("game", "CUSA13801_00")]),
        "uncertain_hyperion_game_ids": [],
    }
    # Raw provider fields stay exactly as imported; identity sits beside them.
    assert {k: sekiro[k] for k in raw} == raw
    unmatched = next(g for g in result["unmatched_games"] if g["source_key"] == "CUSA77777_00")
    assert unmatched["identity_status"] == "unmatched"
    assert unmatched["hyperion_game_id"] is None and unmatched["hyperion_release_id"] is None
    assert unmatched["hyperion_source_id"] == "hyp_s_" + str(first[("game", "CUSA77777_00")])
    (trophy,) = result["recent_trophies"]
    assert trophy["identity_status"] == "release"
    assert trophy["hyperion_release_id"] == format_release_id(ps4)
    assert trophy["earnedDateTime"] == "2026-10-18T01:00:00Z"

    # Sony renames a title and the feeds repeat: no identity rotates or duplicates.
    await drain(db_factory, Library(obscure_name="Obscure Indie: Final Cut"))
    assert await source_ids(db_factory, 101) == first


async def test_evidence_pages_annotate_every_kind_without_touching_raw_data(
    db_factory, account_sessions
):
    await seed_catalog(db_factory)
    await link(db_factory, account_sessions)
    await drain(db_factory, Library())
    async with db_factory() as session:
        for kind in ("game", "title", "definition", "earning", "timepoint"):
            page = await evidence_page(session, 101, account_sessions[101], kind)
            assert page["items"], kind
            for item in page["items"]:
                assert set(item) >= IDENTITY_FIELDS, kind
                assert set(item) - IDENTITY_FIELDS == {"source_key", "observed_at", "data"}
        media = next(
            item
            for item in (await evidence_page(session, 101, account_sessions[101], "game"))["items"]
            if item["source_key"] == "CUSA00001_00"
        )
        assert media["identity_status"] == "excluded" and media["hyperion_source_id"] is None
        earning = (await evidence_page(session, 101, account_sessions[101], "earning"))["items"]
        assert {item["identity_status"] for item in earning} == {"release"}


async def test_source_identities_are_account_scoped_and_leave_with_the_connection(
    db_factory, account_sessions
):
    await seed_catalog(db_factory)
    await link(db_factory, account_sessions, 101)
    await link(db_factory, account_sessions, 202)
    await drain(db_factory, Library(), rounds=48)
    mine, theirs = await source_ids(db_factory, 101), await source_ids(db_factory, 202)
    assert set(mine) == set(theirs) and not set(mine.values()) & set(theirs.values())
    async with db_factory() as session:
        result = await status(session, 202, account_sessions[202])
    shown = {g["hyperion_source_id"] for g in [*result["games"], *result["unmatched_games"]]}
    assert shown <= {"hyp_s_" + str(v) for v in theirs.values()}
    async with db_factory.begin() as session:
        await disconnect(session, 101, account_sessions[101])
    assert await source_ids(db_factory, 101) == {}
    assert await source_ids(db_factory, 202) == theirs


async def test_identity_failure_never_blocks_evidence_and_heals_on_the_next_import(
    db_factory, account_sessions, monkeypatch
):
    from hyperion.psn import worker

    real = worker.mint_source_identities

    async def broken(*args, **kwargs):
        raise RuntimeError("identity derivation failed")

    await seed_catalog(db_factory)
    await link(db_factory, account_sessions)
    monkeypatch.setattr(worker, "mint_source_identities", broken)
    await drain(db_factory, Library())
    async with db_factory() as session:
        stored = {row.source_key for row in await session.scalars(select(PsnEvidence))}
        result = await status(session, 101, account_sessions[101])
    # Provider evidence is committed even though identity derivation failed.
    assert {"CUSA13801_00", "CUSA77777_00", "trophy:NPWR00003_00"} <= stored
    assert {s["status"] for s in result["streams"]} == {"succeeded"}
    assert await source_ids(db_factory, 101) == {}
    monkeypatch.setattr(worker, "mint_source_identities", real)
    async with db_factory.begin() as session:
        from hyperion.models.psn import PsnStream

        for stream in await session.scalars(select(PsnStream)):
            stream.status = "queued"
            stream.available_at = datetime.now(UTC) - timedelta(minutes=1)
    await drain(db_factory, Library())
    assert set(await source_ids(db_factory, 101)) == {
        ("game", "CUSA13801_00"),
        ("game", "CUSA77777_00"),
        ("title", "trophy:NPWR00003_00"),
    }
