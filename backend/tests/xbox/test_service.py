from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from hyperion.config import get_settings
from hyperion.models.xbox import XboxConnection, XboxEvidence, XboxStream
from hyperion.xbox.client import XboxError
from hyperion.xbox.service import connect_verified, disconnect, evidence_page, reserve, status
from hyperion.xbox.worker import run_one

XUID = "2533274800000101"
OTHER_XUID = "2533274800000002"
MODERN, LEGACY = "1234567890", "987654321"
MODERN_SCID = "00000000-0000-0000-0000-000049960001"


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

    async def titles(self, token, xuid, continuation, *, legacy=False):
        assert token == "XBL3.0 x=private-hash;private-xsts" and xuid == XUID
        if legacy:
            # Xbox 360 titles are listed only by the contract-version-1 history, which has
            # its own shape and its own paging; the modern walk never returns them.
            if continuation is None:
                return {
                    "titles": [
                        {
                            "lastPlayed": "2016-12-03T13:36:44.5130000Z",
                            "currentAchievements": 1,
                            "currentGamerscore": 25,
                            "sequence": 1,
                            "titleId": int(LEGACY),
                            "titleType": 1,
                            "platforms": [1],
                            "name": "Legacy Game",
                            "totalAchievements": 1,
                            "totalGamerscore": 1000,
                        }
                    ],
                    "pagingInfo": {"continuationToken": "legacy-2", "totalRecords": 1},
                    "version": "2026-10-22T00:00:00.0000000Z",
                }
            assert continuation == "legacy-2"
            return {"titles": [], "pagingInfo": {"continuationToken": None, "totalRecords": 1}}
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
            ],
            "pagingInfo": {"continuationToken": None, "totalRecords": 1},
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
        # Contract-1 titleachievements lists the title's definitions; it never reports what
        # this player earned, so every row says unlocked false.
        return {
            "achievements": [
                {
                    "id": 7,
                    "titleId": int(LEGACY),
                    "name": "Old",
                    "unlocked": False,
                    "gamerscore": 25,
                    "timeUnlocked": "0001-01-01T00:00:00Z",
                }
            ],
            "pagingInfo": {"continuationToken": None, "totalRecords": 1},
        }

    async def earned_achievements(self, token, xuid, title_id, continuation):
        assert token == "XBL3.0 x=private-hash;private-xsts" and xuid == XUID
        assert title_id == LEGACY and continuation is None
        return {
            "achievements": [
                {
                    "id": 7,
                    "titleId": int(LEGACY),
                    "name": "Old",
                    "unlocked": True,
                    "timeUnlocked": "2009-03-01T10:00:00Z",
                }
            ],
            "pagingInfo": {"continuationToken": None, "totalRecords": 1},
        }

    async def stats(self, token, xuid, scids):
        assert token == "XBL3.0 x=private-hash;private-xsts" and xuid == XUID
        # Xbox 360 titles carry no service config ID, so MinutesPlayed is never asked for them.
        assert set(scids) == {MODERN_SCID}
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


class TwoAccounts(Provider):
    """The same fake history for a second XUID, so two identities can be drained together."""

    async def titles(self, token, xuid, continuation, *, legacy=False):
        return await super().titles(token, XUID, continuation, legacy=legacy)

    async def achievements(self, token, xuid, title_id, *, legacy, continuation):
        return await super().achievements(
            token, XUID, title_id, legacy=legacy, continuation=continuation
        )

    async def earned_achievements(self, token, xuid, title_id, continuation):
        return await super().earned_achievements(token, XUID, title_id, continuation)

    async def stats(self, token, xuid, scids):
        return await super().stats(token, XUID, scids)


async def drain(factory, provider, *, runs=16):
    for i in range(runs):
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
        legacy_title = next(r for r in rows if r.kind == "title" and r.source_key == LEGACY)
        assert legacy_title.data["platform"] == "Xbox360"
        assert legacy_title.data["service_config_id"] is None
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
        # An Xbox 360 title has no service config ID, so no stat is asked for or stored;
        # its play time is reported as unknown, never zero.
        assert LEGACY not in stats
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


async def test_missing_xbox360_history_keeps_modern_titles_and_completes(
    db_factory, account_sessions
):
    class NoLegacy(Provider):
        async def titles(self, token, xuid, continuation, *, legacy=False):
            if legacy:
                raise XboxError("private_or_unavailable")
            return await super().titles(token, xuid, continuation)

    await link(db_factory, account_sessions)
    await drain(db_factory, NoLegacy())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["title"] == 1 and result["counts"]["achievement"] == 3
        assert all(s["status"] == "succeeded" for s in result["streams"])
        # An absent Xbox 360 surface is recorded, never mistaken for a private profile.
        streams = (await session.scalars(select(XboxStream))).all()
        assert {s.checkpoint.get("legacy_history") for s in streams} == {"unavailable"}


async def test_disconnect_during_network_prevents_late_commit(db_factory, account_sessions):
    await link(db_factory, account_sessions)

    class Disconnecting(Provider):
        async def titles(self, token, xuid, continuation, *, legacy=False):
            async with db_factory.begin() as session:
                await disconnect(session, 101, account_sessions[101])
            return await super().titles(token, xuid, continuation, legacy=legacy)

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


async def test_a_second_xbox_account_links_beside_the_first_with_its_own_streams(
    db_factory, account_sessions
):
    first = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        second = await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": OTHER_XUID, "online_id": "OldTag"},
            credentials(),
            None,
        )
    assert second != first
    async with db_factory() as session:
        streams = (await session.scalars(select(XboxStream))).all()
        assert sorted((s.connection_id == second, s.kind) for s in streams) == [
            (False, "achievements"),
            (False, "titles"),
            (True, "achievements"),
            (True, "titles"),
        ]
        result = await status(session, 101, account_sessions[101])
        assert result["connected"] and result["online_id"] == "Gamer"
        assert [c["online_id"] for c in result["connections"]] == ["Gamer", "OldTag"]
        assert [c["id"] for c in result["connections"]] == [str(first), str(second)]


async def test_status_counts_evidence_across_every_identity(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": OTHER_XUID, "online_id": "OldTag"},
            credentials(),
            None,
        )
    await drain(db_factory, TwoAccounts(), runs=48)
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["title"] == 4 and result["counts"]["unlocked"] == 6
        assert all(s["status"] == "succeeded" for s in result["streams"])
        assert sorted(s["online_id"] for s in result["streams"]) == ["Gamer"] * 2 + ["OldTag"] * 2
        by_tag = {c["online_id"]: c for c in result["connections"]}
        assert by_tag["OldTag"]["counts"]["title"] == 2
        assert by_tag["OldTag"]["counts"]["unlocked"] == 3
        assert {s["status"] for s in by_tag["OldTag"]["streams"]} == {"succeeded"}
        assert sorted(t["online_id"] for t in result["titles"]) == ["Gamer"] * 2 + ["OldTag"] * 2
        assert all("online_id" in a for a in result["recent_achievements"])


async def test_sign_in_for_an_already_linked_account_upgrades_it_and_drops_the_reservation(
    db_factory, account_sessions
):
    first = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        placeholder, attempt = await reserve(session, 101, account_sessions[101])
    assert placeholder != first
    async with db_factory.begin() as session:
        upgraded = await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": XUID, "online_id": "Gamer"},
            credentials(),
            placeholder,
            attempt,
        )
    assert upgraded == first
    async with db_factory() as session:
        rows = (await session.scalars(select(XboxConnection))).all()
        assert [c.id for c in rows] == [first]


async def test_renewing_an_identity_while_a_page_is_in_flight_is_busy(db_factory, account_sessions):
    first = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        connection = await session.get(XboxConnection, first)
        connection.lease_token = uuid4()
        connection.lease_until = datetime.now(UTC) + timedelta(seconds=90)
    async with db_factory.begin() as session:
        with pytest.raises(XboxError, match="connection_busy"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": XUID, "online_id": "Gamer"},
                credentials(),
                None,
            )


async def test_removing_one_identity_keeps_the_others_until_all_are_removed(
    db_factory, account_sessions
):
    first = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        second = await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": OTHER_XUID, "online_id": "OldTag"},
            credentials(),
            None,
        )
    async with db_factory.begin() as session:
        await disconnect(session, 101, account_sessions[101], second)
    async with db_factory() as session:
        assert [c.id for c in await session.scalars(select(XboxConnection))] == [first]
    async with db_factory.begin() as session:
        await disconnect(session, 101, account_sessions[101])
    async with db_factory() as session:
        assert await session.scalar(select(XboxConnection)) is None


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
        async def titles(self, token, xuid, continuation, *, legacy=False):
            page = await super().titles(token, xuid, continuation, legacy=legacy)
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
    first = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        second = await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": OTHER_XUID, "online_id": "OldTag"},
            credentials(),
            None,
        )
    await drain(db_factory, TwoAccounts(), runs=48)
    keys = sorted([f"{MODERN}:1", f"{MODERN}:2", f"{MODERN}:3", f"{LEGACY}:7"])
    lower, upper = sorted([first, second])  # Pages walk identities in id order.
    async with db_factory() as session:
        page = await evidence_page(session, 101, account_sessions[101], "achievement")
        # Identity by identity, each in source-key order; the same achievement of two
        # identities is two records.
        assert [(item["connection_id"], item["source_key"]) for item in page["items"]] == [
            (str(lower), key) for key in keys
        ] + [(str(upper), key) for key in keys]
        assert page["next"] is None
        assert all("time_unlocked_quarantine" in item["data"] for item in page["items"])
        after = await evidence_page(
            session, 101, account_sessions[101], "achievement", after=f"{lower}/{keys[2]}"
        )
        assert [(item["connection_id"], item["source_key"]) for item in after["items"]] == [
            (str(lower), keys[3])
        ] + [(str(upper), key) for key in keys]
        other = await evidence_page(session, 202, account_sessions[202], "achievement")
        assert other == {"items": [], "next": None}


async def test_a_later_locked_read_never_revokes_an_observed_unlock(db_factory, account_sessions):
    """Live 2026-10-23: a resumed sync stored every Xbox 360 achievement of fully earned
    titles as locked while the title history kept reporting them earned. An earned
    achievement is permanent: when a later pass's earned list comes back empty, the earlier
    row stands (data and observed_at), and a genuine new unlock still upgrades a locked row."""
    later = datetime.now(UTC) + timedelta(days=1, hours=1)

    class Revoking(Provider):
        locked = False

        async def refresh(self, refresh_token):
            assert refresh_token == "private-refresh"
            return {
                "access_token": "XBL3.0 x=private-hash;private-xsts",
                "refresh_token": "private-refresh-2",
                "expires_at": (later + timedelta(hours=2)).isoformat(),
                "refresh_expires_at": (later + timedelta(days=30)).isoformat(),
            }

        async def earned_achievements(self, token, xuid, title_id, continuation):
            body = await super().earned_achievements(token, xuid, title_id, continuation)
            if self.locked:
                body["achievements"] = []  # The provider "forgets" the earned 360 unlock.
            return body

        async def achievements(self, token, xuid, title_id, *, legacy, continuation):
            body = await super().achievements(
                token, xuid, title_id, legacy=legacy, continuation=continuation
            )
            if self.locked and not legacy:
                body["achievements"][2].update(
                    progressState="Achieved", progression={"timeUnlocked": recent(2)}
                )
            return body

    provider = Revoking()
    await link(db_factory, account_sessions)
    await drain(db_factory, provider)
    async with db_factory() as session:
        first = await session.scalar(
            select(XboxEvidence).where(XboxEvidence.source_key == f"{LEGACY}:7")
        )
        first_observed = first.observed_at
        assert first.data["unlocked"] is True
    provider.locked = True
    for i in range(16):
        await run_one(db_factory, provider, now=later + timedelta(seconds=2 * i))
    async with db_factory() as session:
        rows = {
            r.source_key: r
            for r in await session.scalars(
                select(XboxEvidence).where(XboxEvidence.kind == "achievement")
            )
        }
        kept = rows[f"{LEGACY}:7"]
        assert kept.data["unlocked"] is True
        assert kept.data["time_unlocked"] == "2009-03-01T10:00:00+00:00"
        assert kept.observed_at == first_observed
        upgraded = rows[f"{MODERN}:3"]
        assert upgraded.data["unlocked"] is True and upgraded.observed_at > first_observed
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["unlocked"] == 4
        assert all(s["status"] == "succeeded" for s in result["streams"])
