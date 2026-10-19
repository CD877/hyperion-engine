from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from hyperion.config import get_settings
from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.xbox.client import XboxError
from hyperion.xbox.service import connect_verified, disconnect, evidence_page, reserve, status
from hyperion.xbox.worker import run_one

XUID = "2533274800000101"
MODERN, LEGACY = "1234567890", "987654321"
MODERN_SCID = "00000000-0000-0000-0000-000049960001"
LEGACY_SCID = "00000000-0000-0000-0000-000049960002"


@pytest.fixture(autouse=True)
def encryption(monkeypatch):
    monkeypatch.setattr(get_settings(), "xbox_token_key", SecretStr(Fernet.generate_key().decode()))


def credentials():
    return {
        "access_token": "XBL3.0 x=private-hash;private-xsts",
        "refresh_token": "private-refresh",
        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "refresh_expires_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
    }


async def link(factory, generations, owner=101):
    async with factory.begin() as session:
        return await connect_verified(
            session,
            owner,
            generations[owner],
            {"account_id": XUID, "online_id": "Gamer"},
            credentials(),
            None,
        )


def recent(hours: int) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.0000000Z")


class Provider:
    async def refresh(self, refresh_token):
        raise AssertionError("refresh not expected")

    async def titles(self, token, xuid, continuation):
        assert token == "XBL3.0 x=private-hash;private-xsts" and xuid == XUID
        return {
            "titles": [
                {
                    "titleId": int(MODERN),
                    "serviceConfigId": MODERN_SCID,
                    "name": "Modern Game",
                    "platform": "XboxOne",
                    "lastUnlock": recent(30),
                    "earnedAchievements": 2,
                    "currentGamerscore": 30,
                    "maxGamerscore": 1000,
                },
                {
                    "titleId": int(LEGACY),
                    "serviceConfigId": LEGACY_SCID,
                    "name": "Legacy Game",
                    "platform": "Xbox360",
                    "lastUnlock": "2009-03-01T10:00:00Z",
                    "earnedAchievements": 1,
                    "currentGamerscore": 25,
                    "maxGamerscore": 1000,
                },
            ],
            "pagingInfo": {"continuationToken": None, "totalRecords": 2},
        }

    async def achievements(self, token, xuid, title_id, *, legacy, continuation):
        assert token == "XBL3.0 x=private-hash;private-xsts" and xuid == XUID
        if title_id == MODERN:
            assert not legacy
            return {
                "achievements": [
                    {
                        "id": "1",
                        "name": "First",
                        "description": "Start",
                        "progressState": "Achieved",
                        "progression": {"timeUnlocked": recent(40)},
                        "rewards": [{"type": "Gamerscore", "value": "10"}],
                    },
                    {
                        "id": "2",
                        "name": "Corrupt",
                        "progressState": "Achieved",
                        "progression": {"timeUnlocked": "2099-01-01T00:00:00Z"},
                        "rewards": [{"type": "Gamerscore", "value": "20"}],
                    },
                    {"id": "3", "name": "Later", "progressState": "NotStarted", "progression": {}},
                ],
                "pagingInfo": {"continuationToken": None, "totalRecords": 3},
            }
        assert title_id == LEGACY and legacy
        return {
            "achievements": [
                {
                    "id": 7,
                    "titleId": int(LEGACY),
                    "name": "Old",
                    "unlocked": True,
                    "gamerscore": 25,
                    "timeUnlocked": "2009-03-01T10:00:00Z",
                }
            ],
            "pagingInfo": {"continuationToken": None, "totalRecords": 1},
        }

    async def stats(self, token, xuid, scids):
        assert token == "XBL3.0 x=private-hash;private-xsts" and xuid == XUID
        assert set(scids) == {MODERN_SCID, LEGACY_SCID}
        # Only the modern title reports MinutesPlayed; the legacy one is simply absent.
        return {
            "statlistscollection": [
                {
                    "arrangebyfield": "xuid",
                    "arrangebyfieldid": XUID,
                    "stats": [
                        {"xuid": XUID, "scid": MODERN_SCID, "name": "MinutesPlayed", "value": "754"}
                    ],
                }
            ]
        }


async def drain(factory, provider):
    for i in range(16):
        await run_one(factory, provider, now=datetime.now(UTC) + timedelta(seconds=60 + 2 * i))


async def test_real_storage_imports_both_feeds_and_encrypts_credentials(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        connection = await session.scalar(select(XboxConnection))
        assert b"private-xsts" not in connection.credentials
        assert b"private-refresh" not in connection.credentials
        rows = (await session.scalars(select(XboxEvidence))).all()
        assert {r.kind for r in rows} == {"title", "achievement", "stat", "timepoint"}
        result = await status(session, 101, account_sessions[101])
        assert result["connected"] and result["online_id"] == "Gamer"
        assert result["counts"]["title"] == 2 and result["counts"]["achievement"] == 4
        assert result["counts"]["unlocked"] == 3
        assert all(s["status"] == "succeeded" for s in result["streams"])
        assert {s["kind"] for s in result["streams"]} == {"titles", "achievements"}
        assert "credentials" not in str(result) and "private-" not in str(result)
        other = await status(session, 202, account_sessions[202])
        assert not other["connected"]


async def test_minutes_played_absent_is_unknown_never_zero(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        stats = {
            r.source_key: r.data
            for r in await session.scalars(select(XboxEvidence).where(XboxEvidence.kind == "stat"))
        }
        assert stats[MODERN]["minutes_played"] == 754
        assert stats[LEGACY]["minutes_played"] is None
        result = await status(session, 101, account_sessions[101])
        titles = {t["title_id"]: t for t in result["titles"]}
        assert titles[MODERN]["minutes_played"] == 754
        assert titles[LEGACY]["minutes_played"] is None
        assert titles[MODERN]["name"] == "Modern Game"


async def test_quarantined_unlock_times_are_flagged_in_stored_evidence(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        rows = {
            r.source_key: r.data
            for r in await session.scalars(
                select(XboxEvidence).where(XboxEvidence.kind == "achievement")
            )
        }
        assert rows[f"{MODERN}:1"]["time_unlocked"] is not None
        assert rows[f"{MODERN}:1"]["time_unlocked_quarantine"] is None
        assert rows[f"{MODERN}:2"]["unlocked"] is True
        assert rows[f"{MODERN}:2"]["time_unlocked"] is None
        assert rows[f"{MODERN}:2"]["time_unlocked_quarantine"] == "future"
        assert rows[f"{LEGACY}:7"]["time_unlocked"] == "2009-03-01T10:00:00+00:00"
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["quarantined_unlocks"] == 1
        recent_keys = [a["source_key"] for a in result["recent_achievements"]]
        assert recent_keys[:2] == [f"{MODERN}:1", f"{LEGACY}:7"]
        assert recent_keys[-1] == f"{MODERN}:2"  # Quarantined unlock sorts last, never first.
        assert result["recent_achievements"][0]["title_name"] == "Modern Game"


async def test_achievement_privacy_failure_keeps_title_history(db_factory, account_sessions):
    class PrivateAchievements(Provider):
        async def achievements(self, token, xuid, title_id, *, legacy, continuation):
            raise XboxError("private_or_unavailable")

    await link(db_factory, account_sessions)
    await drain(db_factory, PrivateAchievements())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["title"] == 2
        streams = {s["kind"]: s for s in result["streams"]}
        assert streams["titles"]["status"] == "succeeded"
        # Per-title privacy failures are recorded as partial, not as a dead stream.
        assert streams["achievements"]["status"] == "partial"
        assert streams["achievements"]["error_code"] == "private_or_unavailable"


async def test_disconnect_during_network_prevents_late_commit(db_factory, account_sessions):
    await link(db_factory, account_sessions)

    class Disconnecting(Provider):
        async def titles(self, token, xuid, continuation):
            async with db_factory.begin() as session:
                await disconnect(session, 101, account_sessions[101])
            return await super().titles(token, xuid, continuation)

    await run_one(db_factory, Disconnecting())
    async with db_factory() as session:
        assert await session.scalar(select(XboxConnection)) is None
        assert await session.scalar(select(XboxEvidence)) is None


async def test_stale_connect_cannot_restore_disconnected_connection(db_factory, account_sessions):
    connection_id = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        await disconnect(session, 101, account_sessions[101])
    async with db_factory.begin() as session:
        with pytest.raises(XboxError, match="connection_changed"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": XUID, "online_id": "Gamer"},
                credentials(),
                connection_id,
            )


async def test_switching_xbox_accounts_requires_disconnect_first(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        with pytest.raises(XboxError, match="different_xbox_account"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": "1", "online_id": "Someone Else"},
                credentials(),
                None,
            )


async def test_reserve_fails_closed_without_token_key(db_factory, account_sessions, monkeypatch):
    monkeypatch.setattr(get_settings(), "xbox_token_key", SecretStr(""))
    async with db_factory.begin() as session:
        with pytest.raises(XboxError, match="connector_not_configured"):
            await reserve(session, 101, account_sessions[101])


async def test_second_connect_attempt_supersedes_an_abandoned_oauth_round_trip(
    db_factory, account_sessions
):
    async with db_factory.begin() as session:
        first_id, first_attempt = await reserve(session, 101, account_sessions[101])
    async with db_factory.begin() as session:
        second_id, second_attempt = await reserve(session, 101, account_sessions[101])
    assert first_id == second_id and first_attempt != second_attempt
    async with db_factory.begin() as session:
        with pytest.raises(XboxError, match="connection_changed"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": XUID, "online_id": "Gamer"},
                credentials(),
                first_id,
                first_attempt,
            )


async def test_refresh_is_persisted_before_next_page(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    from hyperion.xbox.service import seal, unseal

    async with db_factory.begin() as session:
        connection = await session.scalar(select(XboxConnection))
        expired = credentials()
        expired["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        connection.credentials = seal(expired)

    class Refresh(Provider):
        async def refresh(self, token):
            assert token == "private-refresh"
            return {**credentials(), "refresh_token": "rotated-refresh"}

    await run_one(db_factory, Refresh())
    async with db_factory() as session:
        connection = await session.scalar(select(XboxConnection))
        assert unseal(connection.credentials)["refresh_token"] == "rotated-refresh"


async def test_expired_refresh_token_blocks_stream_as_reauth_required(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    from hyperion.xbox.service import seal

    async with db_factory.begin() as session:
        connection = await session.scalar(select(XboxConnection))
        expired = credentials()
        expired["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        expired["refresh_expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        connection.credentials = seal(expired)
    await run_one(db_factory, Provider())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        blocked = [s for s in result["streams"] if s["status"] == "blocked"]
        assert blocked and blocked[0]["error_code"] == "reauth_required"


async def test_repeated_pages_cannot_produce_complete_sync(db_factory, account_sessions):
    class RepeatedPage(Provider):
        async def titles(self, token, xuid, continuation):
            page = await super().titles(token, xuid, continuation)
            page["pagingInfo"] = {"continuationToken": "again-" + (continuation or "")}
            return page

    await link(db_factory, account_sessions)
    await drain(db_factory, RepeatedPage())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        titles = next(s for s in result["streams"] if s["kind"] == "titles")
        assert titles["status"] == "blocked" and titles["last_success_at"] is None
        assert titles["error_code"] == "malformed_response"


async def test_bad_title_metadata_records_failure_without_starving_achievements(
    db_factory, account_sessions
):
    class BadStats(Provider):
        async def stats(self, token, xuid, scids):
            return {"statlistscollection": "not-a-list"}

    await link(db_factory, account_sessions)
    await drain(db_factory, BadStats())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        streams = {s["kind"]: s for s in result["streams"]}
        assert streams["titles"]["error_code"] == "malformed_response"
        assert streams["achievements"]["status"] == "succeeded"


async def test_evidence_page_is_owner_scoped_and_keyset_paginated(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        page = await evidence_page(session, 101, account_sessions[101], "achievement")
        assert [item["source_key"] for item in page["items"]] == sorted(
            [f"{MODERN}:1", f"{MODERN}:2", f"{MODERN}:3", f"{LEGACY}:7"]
        )
        assert page["next"] is None
        assert all("time_unlocked_quarantine" in item["data"] for item in page["items"])
        other = await evidence_page(session, 202, account_sessions[202], "achievement")
        assert other == {"items": [], "next": None}
