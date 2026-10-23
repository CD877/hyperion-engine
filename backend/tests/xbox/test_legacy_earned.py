"""Xbox 360 earned state: definitions come from titleachievements, earned state and times
from the contract-1 user achievements list, merged per title before any row is written."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import func, select

from hyperion.config import get_settings
from hyperion.models.xbox import XboxEvidence, XboxStream
from hyperion.xbox.client import XboxError
from hyperion.xbox.worker import run_one
from tests.xbox.test_service import XUID, link

TOKEN = "XBL3.0 x=private-hash;private-xsts"
EARNING, NONE_EARNED = "1111111111", "2222222222"


@pytest.fixture(autouse=True)
def encryption(monkeypatch):
    monkeypatch.setattr(get_settings(), "xbox_token_key", SecretStr(Fernet.generate_key().decode()))


def definition(i: int) -> dict:
    return {"id": i, "name": f"Ach {i}", "unlocked": False, "gamerscore": 10}


def legacy_title(title_id: str, earned: int, total: int) -> dict:
    return {
        "titleId": int(title_id),
        "titleType": 1,
        "platforms": [1],
        "name": f"Game {title_id}",
        "currentAchievements": earned,
        "totalAchievements": total,
        "currentGamerscore": earned * 10,
        "totalGamerscore": total * 10,
    }


class Legacy360:
    """Realistic fake: two 360 titles; definitions and earned lists both paginate.

    EARNING has five definitions (two pages) and three earned (two pages), one of them
    with a corrupt future time. NONE_EARNED has two definitions and nothing earned.
    """

    def __init__(self):
        self.calls: list[tuple] = []

    async def refresh(self, refresh_token):
        raise AssertionError("refresh not expected")

    async def titles(self, token, xuid, continuation, *, legacy=False):
        assert token == TOKEN and xuid == XUID
        if not legacy:
            return {"titles": [], "pagingInfo": {"continuationToken": None}}
        return {
            "titles": [legacy_title(EARNING, 3, 5), legacy_title(NONE_EARNED, 0, 2)],
            "pagingInfo": {"continuationToken": None, "totalRecords": 2},
        }

    async def achievements(self, token, xuid, title_id, *, legacy, continuation):
        assert token == TOKEN and legacy
        self.calls.append(("definitions", title_id, continuation))
        if title_id == NONE_EARNED:
            return {"achievements": [definition(1), definition(2)], "pagingInfo": {}}
        if continuation is None:
            return {
                "achievements": [definition(1), definition(2), definition(3)],
                "pagingInfo": {"continuationToken": "defs-2", "totalRecords": 5},
            }
        assert continuation == "defs-2"
        return {
            "achievements": [definition(4), definition(5)],
            "pagingInfo": {"continuationToken": None, "totalRecords": 5},
        }

    async def earned_achievements(self, token, xuid, title_id, continuation):
        assert token == TOKEN and xuid == XUID
        self.calls.append(("earned", title_id, continuation))
        assert title_id == EARNING, "a title with nothing earned needs no earned call"
        if continuation is None:
            return {
                "achievements": [
                    {"id": 1, "unlocked": True, "timeUnlocked": "2009-03-01T10:00:00Z"},
                    {"id": 4, "unlocked": True, "timeUnlocked": "2099-01-01T00:00:00Z"},
                ],
                "pagingInfo": {"continuationToken": "earned-2", "totalRecords": 3},
            }
        assert continuation == "earned-2"
        return {
            "achievements": [{"id": 5, "unlocked": True, "timeUnlocked": "2010-07-04T18:30:00Z"}],
            "pagingInfo": {"continuationToken": None, "totalRecords": 3},
        }

    async def stats(self, token, xuid, scids):
        raise AssertionError("Xbox 360 titles have no service config id")


async def drain(factory, provider, rounds=40):
    for i in range(rounds):
        await run_one(factory, provider, now=datetime.now(UTC) + timedelta(seconds=60 + 2 * i))


async def achievement_rows(factory) -> dict[str, dict]:
    async with factory() as session:
        return {
            r.source_key: r.data
            for r in await session.scalars(
                select(XboxEvidence).where(XboxEvidence.kind == "achievement")
            )
        }


async def test_360_rows_carry_earned_state_and_match_the_history_summary(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    provider = Legacy360()
    await drain(db_factory, provider)
    rows = await achievement_rows(db_factory)
    achieved = sorted(k for k, d in rows.items() if d["progress_state"] == "Achieved")
    assert achieved == [f"{EARNING}:1", f"{EARNING}:4", f"{EARNING}:5"]
    assert rows[f"{EARNING}:1"]["time_unlocked"] == "2009-03-01T10:00:00+00:00"
    assert rows[f"{EARNING}:5"]["time_unlocked"] == "2010-07-04T18:30:00+00:00"
    # The corrupt time still counts as an unlock but never reaches session inference.
    assert rows[f"{EARNING}:4"]["unlocked"] is True
    assert rows[f"{EARNING}:4"]["time_unlocked"] is None
    assert rows[f"{EARNING}:4"]["time_unlocked_quarantine"] == "future"
    assert rows[f"{NONE_EARNED}:1"]["progress_state"] == "NotStarted"
    assert len(rows) == 7
    # The check the PR states: Achieved count per 360 title equals its earned summary.
    async with db_factory() as session:
        for title in await session.scalars(
            select(XboxEvidence).where(XboxEvidence.kind == "title")
        ):
            count = await session.scalar(
                select(func.count())
                .select_from(XboxEvidence)
                .where(
                    XboxEvidence.kind == "achievement",
                    XboxEvidence.data["title_id"].astext == title.source_key,
                    XboxEvidence.data["progress_state"].astext == "Achieved",
                )
            )
            assert count == title.data["earned_achievements"], title.source_key
        streams = (await session.scalars(select(XboxStream))).all()
        assert {s.kind: s.status for s in streams} == {
            "titles": "succeeded",
            "achievements": "succeeded",
        }
    assert not any(c[0] == "earned" and c[1] == NONE_EARNED for c in provider.calls)


async def test_earned_list_is_complete_before_any_definition_row_is_written(
    db_factory, account_sessions
):
    await link(db_factory, account_sessions)
    provider = Legacy360()
    await drain(db_factory, provider)
    earning = [c for c in provider.calls if c[1] == EARNING]
    assert earning[:2] == [("earned", EARNING, None), ("earned", EARNING, "earned-2")]
    assert earning[2:] == [("definitions", EARNING, None), ("definitions", EARNING, "defs-2")]


async def test_a_pre_fix_checkpoint_restarts_the_title_instead_of_writing_unmerged_rows(
    db_factory, account_sessions
):
    """A walk interrupted mid-title by the deploy that ships this fix resumes safely."""
    await link(db_factory, account_sessions)
    provider = Legacy360()
    await drain(db_factory, provider)
    async with db_factory.begin() as session:
        stream = await session.scalar(select(XboxStream).where(XboxStream.kind == "achievements"))
        # The old code's checkpoint: on EARNING's second definitions page, no earned map.
        stream.checkpoint = {
            "phase": "achievement",
            "title": EARNING,
            "legacy": True,
            "continuation": "defs-2",
            "after": "",
        }
        stream.status = "queued"
        stream.available_at = datetime.now(UTC)
        await session.execute(
            XboxEvidence.__table__.update()
            .where(XboxEvidence.kind == "achievement")
            .values(data=XboxEvidence.data.op("||")({"progress_state": "NotStarted"}))
        )
    provider.calls.clear()
    await drain(db_factory, provider)
    assert provider.calls[0] == ("earned", EARNING, None)
    rows = await achievement_rows(db_factory)
    achieved = sorted(k for k, d in rows.items() if d["progress_state"] == "Achieved")
    assert achieved == [f"{EARNING}:1", f"{EARNING}:4", f"{EARNING}:5"]


async def test_a_refused_earned_list_skips_the_title_rather_than_writing_it_unearned(
    db_factory, account_sessions
):
    class PrivateEarned(Legacy360):
        async def earned_achievements(self, token, xuid, title_id, continuation):
            raise XboxError("private_or_unavailable")

    await link(db_factory, account_sessions)
    await drain(db_factory, PrivateEarned())
    rows = await achievement_rows(db_factory)
    assert not any(k.startswith(EARNING + ":") for k in rows)
    assert rows[f"{NONE_EARNED}:1"]["progress_state"] == "NotStarted"
    async with db_factory() as session:
        stream = await session.scalar(select(XboxStream).where(XboxStream.kind == "achievements"))
        assert stream.status == "partial" and stream.error_code == "private_or_unavailable"


async def test_repeated_earned_ids_across_pages_block_the_stream(db_factory, account_sessions):
    class RepeatingEarned(Legacy360):
        async def earned_achievements(self, token, xuid, title_id, continuation):
            page = await super().earned_achievements(token, xuid, title_id, continuation)
            if continuation is not None:
                page["achievements"] = [
                    {"id": 1, "unlocked": True, "timeUnlocked": "2009-03-01T10:00:00Z"}
                ]
            return page

    await link(db_factory, account_sessions)
    await drain(db_factory, RepeatingEarned())
    rows = await achievement_rows(db_factory)
    assert not any(k.startswith(EARNING + ":") for k in rows)
    async with db_factory() as session:
        stream = await session.scalar(select(XboxStream).where(XboxStream.kind == "achievements"))
        assert stream.status == "blocked" and stream.error_code == "malformed_response"
