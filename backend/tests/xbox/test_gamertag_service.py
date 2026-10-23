"""Gamertag links run the same streams with Hyperion's sealed reader credential."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from hyperion.config import get_settings
from hyperion.models.xbox import XboxConnection, XboxEvidence, XboxReaderCredential
from hyperion.xbox.client import XboxError
from hyperion.xbox.service import (
    connect_gamertag,
    connect_verified,
    reader,
    reader_tokens,
    status,
    store_reader,
    unseal,
)
from hyperion.xbox.worker import run_one
from tests.xbox.test_service import LEGACY, MODERN, Provider, credentials, drain

XUID = "2533274800000101"
READER_XUID = "2533274000000001"


@pytest.fixture(autouse=True)
def encryption(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "xbox_token_key", SecretStr(Fernet.generate_key().decode()))
    monkeypatch.setattr(settings, "xbox_reader_operator_steam_id", 101)


def reader_credentials(**overrides):
    base = {
        "access_token": "XBL3.0 x=reader-hash;reader-xsts",
        "refresh_token": "reader-refresh",
        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "refresh_expires_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
    }
    return {**base, **overrides}


async def seed_reader(factory, **overrides):
    async with factory.begin() as session:
        await store_reader(
            session,
            {"account_id": READER_XUID, "online_id": "HyperionReader"},
            reader_credentials(**overrides),
        )


async def link_gamertag(factory, generations, owner=101):
    async with factory.begin() as session:
        return await connect_gamertag(
            session, owner, generations[owner], {"account_id": XUID, "online_id": "Gamer"}
        )


class ReaderProvider(Provider):
    """The fake upstream only accepts the reader's token, never a per-user one."""

    expected = "XBL3.0 x=reader-hash;reader-xsts"

    async def titles(self, token, xuid, continuation, *, legacy=False):
        assert token == self.expected and xuid == XUID
        return await super().titles(
            "XBL3.0 x=private-hash;private-xsts", xuid, continuation, legacy=legacy
        )

    async def achievements(self, token, xuid, title_id, *, legacy, continuation):
        assert token == self.expected
        return await super().achievements(
            "XBL3.0 x=private-hash;private-xsts",
            xuid,
            title_id,
            legacy=legacy,
            continuation=continuation,
        )

    async def earned_achievements(self, token, xuid, title_id, continuation):
        assert token == self.expected
        return await super().earned_achievements(
            "XBL3.0 x=private-hash;private-xsts", xuid, title_id, continuation
        )

    async def stats(self, token, xuid, scids):
        assert token == self.expected
        return await super().stats("XBL3.0 x=private-hash;private-xsts", xuid, scids)


async def test_reader_credential_is_sealed_single_row_and_reported_without_secrets(
    db_factory, account_sessions
):
    await seed_reader(db_factory)
    await seed_reader(db_factory, refresh_token="second-refresh")  # replaces, never duplicates
    async with db_factory() as session:
        rows = (await session.scalars(select(XboxReaderCredential))).all()
        assert len(rows) == 1 and rows[0].id == 1
        assert b"second-refresh" not in rows[0].credentials
        assert unseal(rows[0].credentials)["refresh_token"] == "second-refresh"
        row = await reader(session)
        assert row is not None and row.online_id == "HyperionReader"
        result = await status(session, 101, account_sessions[101])
        assert result["reader"] == {
            "available": True,
            "online_id": "HyperionReader",
            "operator": True,
        }
        other = await status(session, 202, account_sessions[202])
        assert other["reader"]["operator"] is False and other["reader"]["available"] is True
        assert "reader-refresh" not in str(result) and "reader-xsts" not in str(result)


async def test_gamertag_link_stores_no_credential_and_runs_streams_with_the_reader(
    db_factory, account_sessions
):
    await seed_reader(db_factory)
    await link_gamertag(db_factory, account_sessions)
    async with db_factory() as session:
        connection = await session.scalar(select(XboxConnection))
        assert connection.link_mode == "gamertag" and connection.credentials is None
        assert connection.account_id == XUID and connection.online_id == "Gamer"
    await drain(db_factory, ReaderProvider())
    async with db_factory() as session:
        rows = (await session.scalars(select(XboxEvidence))).all()
        assert {r.kind for r in rows} == {"title", "achievement", "stat", "timepoint"}
        result = await status(session, 101, account_sessions[101])
        assert result["connected"] and result["link_mode"] == "gamertag"
        assert result["counts"]["title"] == 2 and result["counts"]["unlocked"] == 3
        assert all(s["status"] == "succeeded" for s in result["streams"])
        assert [t["title_id"] for t in result["titles"]] == [MODERN, LEGACY]


async def test_gamertag_link_without_a_reader_blocks_as_reader_not_configured(
    db_factory, account_sessions
):
    await link_gamertag(db_factory, account_sessions)
    await run_one(db_factory, ReaderProvider())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        blocked = [s for s in result["streams"] if s["status"] == "blocked"]
        assert blocked and blocked[0]["error_code"] == "reader_not_configured"
        assert await session.scalar(select(XboxEvidence)) is None


async def test_reader_refresh_is_rotated_and_persisted_under_its_own_lease(
    db_factory, account_sessions
):
    await seed_reader(db_factory, expires_at=(datetime.now(UTC) - timedelta(seconds=1)).isoformat())
    await link_gamertag(db_factory, account_sessions)

    class Refreshing(ReaderProvider):
        async def refresh(self, token):
            assert token == "reader-refresh"
            return reader_credentials(refresh_token="rotated-reader-refresh")

    await run_one(db_factory, Refreshing())
    async with db_factory() as session:
        row = await reader(session)
        assert unseal(row.credentials)["refresh_token"] == "rotated-reader-refresh"
        assert row.lease_token is None and row.lease_until is None


async def test_expired_reader_refresh_blocks_gamertag_streams_as_reader_reauth_required(
    db_factory, account_sessions
):
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    await seed_reader(db_factory, expires_at=past, refresh_expires_at=past)
    await link_gamertag(db_factory, account_sessions)
    await run_one(db_factory, ReaderProvider())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        blocked = [s for s in result["streams"] if s["status"] == "blocked"]
        assert blocked and blocked[0]["error_code"] == "reader_reauth_required"


async def test_private_gamertag_history_blocks_with_private_or_unavailable(
    db_factory, account_sessions
):
    class Private(ReaderProvider):
        async def titles(self, token, xuid, continuation, *, legacy=False):
            raise XboxError("private_or_unavailable")

    await seed_reader(db_factory)
    await link_gamertag(db_factory, account_sessions)
    await drain(db_factory, Private())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert {s["status"] for s in result["streams"]} == {"blocked"}
        assert {s["error_code"] for s in result["streams"]} == {"private_or_unavailable"}


async def test_another_gamertag_links_beside_the_signed_in_account(db_factory, account_sessions):
    async with db_factory.begin() as session:
        await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": "1", "online_id": "Me"},
            credentials(),
            None,
        )
    async with db_factory.begin() as session:
        added = await connect_gamertag(
            session, 101, account_sessions[101], {"account_id": XUID, "online_id": "Gamer"}
        )
    # The same account keeps its richer signed-in link when a gamertag lookup repeats it.
    async with db_factory.begin() as session:
        kept = await connect_gamertag(
            session, 101, account_sessions[101], {"account_id": "1", "online_id": "Me"}
        )
    async with db_factory() as session:
        rows = {c.online_id: c for c in await session.scalars(select(XboxConnection))}
        assert rows["Me"].id == kept and rows["Me"].link_mode == "signed_in"
        assert rows["Me"].credentials is not None
        assert rows["Gamer"].id == added and rows["Gamer"].link_mode == "gamertag"
        assert rows["Gamer"].credentials is None
        result = await status(session, 101, account_sessions[101])
        assert [c["online_id"] for c in result["connections"]] == ["Me", "Gamer"]
        assert [c["link_mode"] for c in result["connections"]] == ["signed_in", "gamertag"]


async def test_signing_in_upgrades_a_gamertag_link_for_the_same_account(
    db_factory, account_sessions
):
    await seed_reader(db_factory)
    await link_gamertag(db_factory, account_sessions)
    async with db_factory.begin() as session:
        await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": XUID, "online_id": "Gamer"},
            credentials(),
            None,
        )
    async with db_factory() as session:
        connection = await session.scalar(select(XboxConnection))
        assert connection.link_mode == "signed_in" and connection.credentials is not None


async def test_reader_tokens_fail_closed_without_the_token_key(db_factory, monkeypatch):
    await seed_reader(db_factory)
    monkeypatch.setattr(get_settings(), "xbox_token_key", SecretStr(""))
    with pytest.raises(XboxError, match="connector_not_configured"):
        await reader_tokens(db_factory, ReaderProvider(), datetime.now(UTC))
