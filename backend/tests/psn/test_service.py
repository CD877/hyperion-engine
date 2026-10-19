from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from hyperion.config import get_settings
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.psn.client import PsnError
from hyperion.psn.service import connect_verified, disconnect, status
from hyperion.psn.worker import run_one


@pytest.fixture(autouse=True)
def encryption(monkeypatch):
    monkeypatch.setattr(get_settings(), "psn_token_key", SecretStr(Fernet.generate_key().decode()))


def credentials():
    return {
        "access_token": "private-access",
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
            {"account_id": "12345678901234567890", "online_id": "Example"},
            credentials(),
            None,
        )


class Provider:
    async def get(self, token, path, **params):
        assert token == "private-access"
        if "/gamelist/" in path:
            return {
                "titles": [
                    {
                        "titleId": "PPSA1_00",
                        "name": "Example",
                        "playDuration": "PT2H",
                        "playCount": 2,
                    }
                ],
                "totalItemCount": 1,
            }
        if path.endswith("trophyTitles"):
            return {
                "trophyTitles": [
                    {
                        "npCommunicationId": "NPWR1_00",
                        "npServiceName": "trophy2",
                        "trophyTitleName": "Example",
                        "earnedTrophies": {"gold": 1},
                    }
                ],
                "totalItemCount": 1,
            }
        if "/users/" in path:
            return {
                "trophies": [
                    {
                        "trophyId": 1,
                        "earned": True,
                        "earnedDateTime": "2026-10-18T01:00:00Z",
                        "progress": "100",
                    }
                ],
                "totalItemCount": 1,
            }
        return {
            "trophies": [
                {
                    "trophyId": 1,
                    "trophyType": "gold",
                    "trophyName": "Master",
                    "trophyDetail": "Finish the story",
                    "trophyGroupId": "default",
                }
            ],
            "totalItemCount": 1,
        }


async def drain(factory, provider):
    for i in range(12):
        await run_one(factory, provider, now=datetime.now(UTC) + timedelta(seconds=60 + 2 * i))


async def test_real_storage_imports_both_feeds_and_encrypts_credentials(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    await drain(db_factory, Provider())
    async with db_factory() as session:
        connection = await session.scalar(select(PsnConnection))
        assert b"private-access" not in connection.credentials
        rows = (await session.scalars(select(PsnEvidence))).all()
        assert {r.kind for r in rows} == {"game", "timepoint", "title", "definition", "earning"}
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["game"] == 1 and result["counts"]["earning"] == 1
        assert all(s["status"] == "succeeded" for s in result["streams"])
        assert "credentials" not in str(result) and "private-access" not in str(result)
        other = await status(session, 202, account_sessions[202])
        assert not other["connected"]


async def test_trophy_privacy_failure_keeps_played_games(db_factory, account_sessions):
    class PrivateTrophies(Provider):
        async def get(self, token, path, **params):
            if "/trophy/" in path:
                raise PsnError("private_or_unavailable")
            return await super().get(token, path, **params)

    await link(db_factory, account_sessions)
    await drain(db_factory, PrivateTrophies())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        assert result["counts"]["game"] == 1
        assert {s["kind"]: s["status"] for s in result["streams"]} == {
            "games": "succeeded",
            "trophies": "blocked",
        }


async def test_disconnect_during_network_prevents_late_commit(db_factory, account_sessions):
    await link(db_factory, account_sessions)

    class Disconnecting(Provider):
        async def get(self, token, path, **params):
            async with db_factory.begin() as session:
                await disconnect(session, 101, account_sessions[101])
            return await super().get(token, path, **params)

    await run_one(db_factory, Disconnecting())
    async with db_factory() as session:
        assert await session.scalar(select(PsnConnection)) is None
        assert await session.scalar(select(PsnEvidence)) is None


async def test_stale_connect_cannot_restore_disconnected_connection(db_factory, account_sessions):
    connection_id = await link(db_factory, account_sessions)
    async with db_factory.begin() as session:
        await disconnect(session, 101, account_sessions[101])
    async with db_factory.begin() as session:
        with pytest.raises(PsnError, match="connection_changed"):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": "12345678901234567890", "online_id": "Example"},
                credentials(),
                connection_id,
            )


async def test_refresh_is_persisted_before_next_page(db_factory, account_sessions):
    await link(db_factory, account_sessions)
    from hyperion.psn.service import seal, unseal

    async with db_factory.begin() as session:
        connection = await session.scalar(select(PsnConnection))
        expired = credentials()
        expired["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        connection.credentials = seal(expired)

    class Refresh(Provider):
        async def refresh(self, token):
            assert token == "private-refresh"
            return {**credentials(), "refresh_token": "rotated-refresh"}

    await run_one(db_factory, Refresh())
    async with db_factory() as session:
        connection = await session.scalar(select(PsnConnection))
        assert unseal(connection.credentials)["refresh_token"] == "rotated-refresh"


async def test_repeated_ids_across_pages_cannot_produce_complete_sync(db_factory, account_sessions):
    class RepeatedPage(Provider):
        async def get(self, token, path, **params):
            if "/gamelist/" in path:
                return {
                    "titles": [{"titleId": "A"}],
                    "totalItemCount": 2,
                    "nextOffset": params["offset"] + 1,
                }
            return await super().get(token, path, **params)

    await link(db_factory, account_sessions)
    await drain(db_factory, RepeatedPage())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        games = next(s for s in result["streams"] if s["kind"] == "games")
        assert games["status"] == "blocked" and games["last_success_at"] is None


async def test_bad_metadata_records_failure_and_does_not_starve_trophies(
    db_factory, account_sessions
):
    class BadMetadata(Provider):
        async def get(self, token, path, **params):
            if "/gamelist/" in path:
                return {
                    "titles": [{"titleId": "A", "concept": {"id": 1, "titleIds": 3}}],
                    "totalItemCount": 1,
                }
            return await super().get(token, path, **params)

    await link(db_factory, account_sessions)
    await drain(db_factory, BadMetadata())
    async with db_factory() as session:
        result = await status(session, 101, account_sessions[101])
        streams = {s["kind"]: s for s in result["streams"]}
        assert streams["games"]["error_code"] == "malformed_response"
        assert streams["trophies"]["status"] == "succeeded"
