"""Public-profile GOG lane: fenced worker, checkpointed pages, quarantine, no credential."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from hyperion.config import get_settings
from hyperion.gog.client import GogError, extract_profiles_data
from hyperion.gog.service import (
    connect_verified,
    disconnect,
    evidence_page,
    reserve,
    seal,
    status,
    unseal,
)
from hyperion.gog.worker import run_one
from hyperion.models.gog import GogConnection, GogEvidence, GogStream

FIXTURES = Path(__file__).parent / "fixtures"
USER_ID = "49273858123456"
USERNAME = "Example_Player"
WITCHER, BG2, STARDEW, CYBERPUNK = "1207658930", "1207664643", "1435830261", "1423049311"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


async def link(factory, generations, owner=101):
    async with factory.begin() as session:
        return await connect_verified(
            session, owner, generations[owner], {"account_id": USER_ID, "online_id": USERNAME}, None
        )


class Provider:
    def __init__(self):
        self.pages: list[int] = []
        self.games_fetched: list[str] = []

    async def profile(self, username):
        raise AssertionError("profile is resolved at connect time, never by the worker")

    async def games(self, username, page):
        assert username == USERNAME
        self.pages.append(page)
        if page == 1:
            return json.loads(fixture("games_stats_page.json"))
        if page == 2:
            return {
                "page": 2,
                "pages": 2,
                "_embedded": {
                    "items": [
                        {
                            "game": {
                                "id": CYBERPUNK,
                                "title": "Cyberpunk 2077",
                                "achievementSupport": True,
                            },
                            "stats": {
                                USER_ID: {"playtime": 10, "lastSession": "2009-01-01T00:00:00Z"}
                            },
                        }
                    ]
                },
            }
        raise AssertionError("the declared page count bounds the walk")

    async def achievements(self, username, game_id, user_id):
        assert username == USERNAME and user_id == USER_ID
        self.games_fetched.append(game_id)
        if game_id == WITCHER:
            return extract_profiles_data(fixture("game_achievements_page.html"), "achievements")
        if game_id == BG2:
            return [
                {
                    "achievement": {"achievement_key": "EPOCH", "name": "Zero Clock"},
                    "stats": {USER_ID: {"isUnlocked": True, "unlockDate": 0}},
                }
            ]
        if game_id == CYBERPUNK:
            return []
        raise AssertionError(f"games without achievement support are never fetched: {game_id}")


async def drain(factory, provider):
    for i in range(24):
        await run_one(factory, provider, now=datetime.now(UTC) + timedelta(seconds=60 + 2 * i))


async def test_public_profile_imports_games_and_achievements_without_any_credential(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        connection = await session.scalar(select(GogConnection))
        assert connection.credentials is None
        assert connection.account_id == USER_ID and connection.online_id == USERNAME
        rows = (await session.scalars(select(GogEvidence))).all()
        assert {r.kind for r in rows} == {"game", "achievement", "timepoint"}
        result = await status(session, 101, account_sessions[101])
        assert result["connected"] and result["online_id"] == USERNAME
        assert result["configured"] is True
        assert result["counts"]["game"] == 4 and result["counts"]["achievement"] == 4
        assert result["counts"]["unlocked"] == 3
        assert all(s["status"] == "succeeded" for s in result["streams"])
        assert {s["kind"] for s in result["streams"]} == {"games", "achievements"}
        assert "credentials" not in str(result)
        other = await status(session, 202, account_sessions[202])
        assert not other["connected"]


async def test_playtime_absent_is_unknown_never_zero_and_games_sort_by_last_session(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        games = {
            r.source_key: r.data
            for r in await session.scalars(select(GogEvidence).where(GogEvidence.kind == "game"))
        }
        assert games[WITCHER]["playtime_minutes"] == 6150
        assert games[BG2]["playtime_minutes"] is None
        assert games[STARDEW]["playtime_minutes"] is None
        assert games[STARDEW]["last_session_quarantine"] == "missing"
        result = await status(session, 101, account_sessions[101])
        assert [g["game_id"] for g in result["games"]] == [WITCHER, BG2, CYBERPUNK, STARDEW]
        assert result["games"][0]["title"] == "The Witcher 3: Wild Hunt"
        assert result["games"][1]["playtime_minutes"] is None
        timepoints = {
            r.source_key
            for r in await session.scalars(
                select(GogEvidence).where(GogEvidence.kind == "timepoint")
            )
        }
        assert len(timepoints) == 4 and all(":" in key for key in timepoints)


async def test_quarantined_unlock_times_are_flagged_in_stored_evidence(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        rows = {
            r.source_key: r.data
            for r in await session.scalars(
                select(GogEvidence).where(GogEvidence.kind == "achievement")
            )
        }
        assert rows[f"{WITCHER}:LIVING_LEGEND"]["unlock_time"] == "2024-09-28T19:14:05+00:00"
        assert rows[f"{WITCHER}:LIVING_LEGEND"]["unlock_time_quarantine"] is None
        assert rows[f"{WITCHER}:CLOCK_SKEW"]["unlocked"] is True
        assert rows[f"{WITCHER}:CLOCK_SKEW"]["unlock_time"] is None
        assert rows[f"{WITCHER}:CLOCK_SKEW"]["unlock_time_quarantine"] == "future"
        assert rows[f"{BG2}:EPOCH"]["unlock_time_quarantine"] == "epoch_zero"
        assert rows[f"{WITCHER}:STILL_LOCKED"]["unlocked"] is False
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["quarantined_unlocks"] == 2
        recent = [a["source_key"] for a in result["recent_achievements"]]
        assert recent[0] == f"{WITCHER}:LIVING_LEGEND"
        assert set(recent[1:]) == {f"{WITCHER}:CLOCK_SKEW", f"{BG2}:EPOCH"}  # Quarantined last.
        assert result["recent_achievements"][0]["game_title"] == "The Witcher 3: Wild Hunt"


async def test_resumed_jobs_never_refetch_completed_pages_or_games(db_factory, account_sessions):
    provider = Provider()
    await link(db_factory, account_sessions)
    await drain(db_factory, provider)
    # Each stream walks the two stats pages once; each supported game page is read once.
    assert sorted(provider.pages) == [1, 1, 2, 2]
    assert sorted(provider.games_fetched) == sorted([WITCHER, BG2, CYBERPUNK])


async def test_changed_game_page_fails_that_game_only(db_factory, account_sessions):
    class ChangedLayout(Provider):
        async def achievements(self, username, game_id, user_id):
            if game_id == WITCHER:
                raise GogError("malformed_response")
            return await super().achievements(username, game_id, user_id)

    await link(db_factory, account_sessions)
    await drain(db_factory, ChangedLayout())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["game"] == 4
        assert result["counts"]["achievement"] == 1  # BG2 still imported.
        streams = {s["kind"]: s for s in result["streams"]}
        assert streams["games"]["status"] == "succeeded"
        assert streams["achievements"]["status"] == "partial"
        assert streams["achievements"]["error_code"] == "malformed_response"


async def test_profile_turning_private_blocks_streams_terminally(db_factory, account_sessions):
    class WentPrivate(Provider):
        async def games(self, username, page):
            raise GogError("private_profile")

    await link(db_factory, account_sessions)
    await drain(db_factory, WentPrivate())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert {s["status"] for s in result["streams"]} == {"blocked"}
        assert {s["error_code"] for s in result["streams"]} == {"private_profile"}
        assert result["counts"] == {} or result["counts"].get("game") is None


async def test_rate_limit_backs_off_then_completes(db_factory, account_sessions):
    class Limited(Provider):
        def __init__(self):
            super().__init__()
            self.limited = False

        async def games(self, username, page):
            if not self.limited:
                self.limited = True
                raise GogError("provider_rate_limited")
            return await super().games(username, page)

    await link(db_factory, account_sessions)
    start = datetime.now(UTC)
    await run_one(db_factory, Limited(), now=start)
    async with db_factory() as session:
        stream = await session.scalar(select(GogStream).where(GogStream.attempts > 0))
        assert stream.status == "queued" and stream.error_code == "provider_rate_limited"
        assert stream.available_at >= start + timedelta(seconds=100)
    provider = Limited()
    provider.limited = True
    for i in range(24):
        await run_one(db_factory, provider, now=start + timedelta(seconds=200 + 2 * i))
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert {s["status"] for s in result["streams"]} == {"succeeded"}


async def test_repeated_pages_cannot_produce_complete_sync(db_factory, account_sessions):
    class RepeatedPage(Provider):
        async def games(self, username, page):
            body = await super().games(username, 1)
            body.pop("pages", None)  # Unknown page count: only an empty page may end the walk.
            return body

    await link(db_factory, account_sessions)
    await drain(db_factory, RepeatedPage())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        games = next(s for s in result["streams"] if s["kind"] == "games")
        assert games["status"] == "blocked" and games["last_success_at"] is None
        assert games["error_code"] == "malformed_response"


async def test_disconnect_during_network_prevents_late_commit(db_factory, account_sessions):
    await link(db_factory, account_sessions)

    class Disconnecting(Provider):
        async def games(self, username, page):
            async with db_factory.begin() as session:
                await disconnect(session, 101, account_sessions[101])
            return await super().games(username, page)

    await run_one(db_factory, Disconnecting())
    async with db_factory() as session:
        assert await session.scalar(select(GogConnection)) is None
        assert await session.scalar(select(GogEvidence)) is None


async def test_stale_connect_cannot_restore_disconnected_connection(db_factory, account_sessions):
    connection_id = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        await disconnect(session, 101, account_sessions[101])
    async with db_factory.begin() as session:
        with pytest.raises(GogError, match="connection_changed"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": USER_ID, "online_id": USERNAME},
                connection_id,
            )


async def test_switching_gog_accounts_requires_disconnect_first(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        with pytest.raises(GogError, match="different_gog_account"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": "1", "online_id": "someone_else"},
                None,
            )


async def test_second_connect_attempt_supersedes_an_abandoned_one(db_factory, account_sessions):
    async with db_factory.begin() as session:
        first_id, first_attempt = await reserve(session, 101, account_sessions[101])
    async with db_factory.begin() as session:
        second_id, second_attempt = await reserve(session, 101, account_sessions[101])
    assert first_id == second_id and first_attempt != second_attempt
    async with db_factory.begin() as session:
        with pytest.raises(GogError, match="connection_changed"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": USER_ID, "online_id": USERNAME},
                first_id,
                first_attempt,
            )


async def test_public_route_needs_no_token_key_but_the_private_seam_does(
    db_factory, account_sessions, monkeypatch
):
    monkeypatch.setattr(get_settings(), "gog_token_key", SecretStr(""))
    async with db_factory.begin() as session:
        assert await reserve(session, 101, account_sessions[101])
    with pytest.raises(GogError, match="connector_not_configured"):
        seal({"cookie": "private-value"})
    monkeypatch.setattr(get_settings(), "gog_token_key", SecretStr(Fernet.generate_key().decode()))
    sealed = seal({"cookie": "private-value"})
    assert b"private-value" not in sealed
    assert unseal(sealed) == {"cookie": "private-value"}


async def test_evidence_page_is_owner_scoped_and_keyset_paginated(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        page = await evidence_page(session, 101, account_sessions[101], "achievement")
        assert [item["source_key"] for item in page["items"]] == sorted(
            [
                f"{WITCHER}:LIVING_LEGEND",
                f"{WITCHER}:CLOCK_SKEW",
                f"{WITCHER}:STILL_LOCKED",
                f"{BG2}:EPOCH",
            ]
        )
        assert page["next"] is None
        assert all("unlock_time_quarantine" in item["data"] for item in page["items"])
        other = await evidence_page(session, 202, account_sessions[202], "achievement")
        assert other == {"items": [], "next": None}
