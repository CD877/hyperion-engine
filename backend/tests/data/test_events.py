"""Real ledger transactions: reports are not observed behavior."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from hyperion.auth.models import User
from hyperion.data_versions import AccountChanged
from hyperion.models.data_version import UserDataVersion
from hyperion.models.recommendation_event import RecommendationEvent
from hyperion.private_api_contract import EventCreate

AT = datetime(2026, 10, 15, 13, tzinfo=UTC)


async def send(factory, generations, run, event, owner=101, at=AT):
    from hyperion.recommendation_events.service import record_event

    async with factory.begin() as s:
        return await record_event(
            s, owner, run.run_id, event, at, expected_auth_generation=generations[owner]
        )


async def test_intent_replay_concurrency_conflict_and_truth(
    db_factory, account_generations, saved_run
):
    from hyperion.recommendation_events.service import list_run_events

    event = EventCreate(
        event_id=uuid4(), impression_id=saved_run.items[0].impression_id, kind="intended_play"
    )
    results = await asyncio.gather(
        *(send(db_factory, account_generations, saved_run, event) for _ in range(2))
    )
    assert sorted(r.created for r in results) == [False, True]
    assert results[0].receipt == results[1].receipt
    with pytest.raises(HTTPException) as conflict:
        await send(
            db_factory, account_generations, saved_run, event.model_copy(update={"note": "changed"})
        )
    assert conflict.value.status_code == 409
    async with db_factory() as s:
        events = await list_run_events(
            s, 101, saved_run.run_id, expected_auth_generation=account_generations[101]
        )
        versions = await s.get(UserDataVersion, 101)
        assert versions.feedback_revision == 1 and versions.state_revision == 0
    assert len(events) == 1 and events[0].kind == "intended_play"
    assert events[0].source == "user_report"


@pytest.mark.parametrize(
    "kind,feedback",
    [
        ("impression_visible", 0),
        ("why_opened", 0),
        ("store_opened", 0),
        ("started_reported", 1),
        ("enjoyed_reported", 1),
        ("returned_reported", 1),
    ],
)
async def test_only_reports_change_feedback(
    db_factory, account_generations, saved_run, kind, feedback
):
    event = EventCreate(event_id=uuid4(), impression_id=saved_run.items[0].impression_id, kind=kind)
    await send(db_factory, account_generations, saved_run, event)
    async with db_factory() as s:
        versions = await s.get(UserDataVersion, 101)
        assert (versions.feedback_revision, versions.state_revision) == (feedback, 0)
        assert (await s.get(User, 101)).last_active_at == AT


async def test_tenant_ids_and_rollback(
    db_factory, account_generations, saved_run, saved_run_factory
):
    from hyperion.recommendation_events.service import record_event

    other = await saved_run_factory(steam_id=202)
    eid = uuid4()
    for owner, run in [(101, saved_run), (202, other)]:
        await send(
            db_factory,
            account_generations,
            run,
            EventCreate(
                event_id=eid, impression_id=run.items[0].impression_id, kind="intended_buy"
            ),
            owner,
        )
    with pytest.raises(HTTPException) as foreign:
        await send(
            db_factory,
            account_generations,
            saved_run,
            EventCreate(
                event_id=uuid4(), impression_id=other.items[0].impression_id, kind="intended_play"
            ),
        )
    assert foreign.value.status_code == 404
    with pytest.raises(AccountChanged):
        async with db_factory.begin() as s:
            await record_event(
                s,
                101,
                saved_run.run_id,
                EventCreate(
                    event_id=uuid4(),
                    impression_id=saved_run.items[0].impression_id,
                    kind="intended_play",
                ),
                AT,
                expected_auth_generation=uuid4(),
            )
    with pytest.raises(RuntimeError):
        async with db_factory.begin() as s:
            await record_event(
                s,
                101,
                saved_run.run_id,
                EventCreate(
                    event_id=uuid4(),
                    impression_id=saved_run.items[0].impression_id,
                    kind="started_reported",
                ),
                AT + timedelta(hours=1),
                expected_auth_generation=account_generations[101],
            )
            raise RuntimeError("rollback")
    async with db_factory() as s:
        assert await s.scalar(select(func.count()).select_from(RecommendationEvent)) == 2
        assert (await s.get(UserDataVersion, 101)).feedback_revision == 1
        assert (await s.get(User, 101)).last_active_at == AT


@pytest.mark.parametrize(
    "zone,at,expiry",
    [
        (None, "2026-10-15T23:00:00+00:00", "2026-10-16T00:00:00+00:00"),
        ("Europe/London", "2026-03-29T00:30:00+00:00", "2026-03-29T23:00:00+00:00"),
        ("Europe/London", "2026-10-25T00:30:00+00:00", "2026-10-26T00:00:00+00:00"),
    ],
)
async def test_dismissal_expiry_digest_and_revision(
    db_factory, account_generations, saved_run, zone, at, expiry
):
    from hyperion.preferences.service import replace_preferences
    from hyperion.recommendation_events.service import get_active_dismissals

    now = datetime.fromisoformat(at)
    async with db_factory.begin() as s:
        await replace_preferences(
            s, 101, 0, {}, timezone=zone, expected_auth_generation=account_generations[101]
        )
        empty = await get_active_dismissals(
            s, 101, now, expected_auth_generation=account_generations[101]
        )
    event = EventCreate(
        event_id=uuid4(),
        impression_id=saved_run.items[0].impression_id,
        kind="dismissed",
        scope="until_tomorrow",
        reason="not_tonight",
    )
    result = await send(db_factory, account_generations, saved_run, event, at=now)
    assert result.receipt.expires_at == datetime.fromisoformat(expiry)
    await send(db_factory, account_generations, saved_run, event, at=now + timedelta(minutes=1))
    async with db_factory() as s:
        active = await get_active_dismissals(
            s, 101, now, expected_auth_generation=account_generations[101]
        )
        expired = await get_active_dismissals(
            s, 101, result.receipt.expires_at, expected_auth_generation=account_generations[101]
        )
        versions = await s.get(UserDataVersion, 101)
        assert (versions.feedback_revision, versions.state_revision) == (0, 1)
    assert active.app_ids == frozenset({730}) and active.digest != empty.digest
    assert expired == empty


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "started_reported"},
        {"note": "different"},
        {"scope": "until_tomorrow"},
        {"reason": "already_known"},
    ],
)
async def test_each_canonical_field_conflicts(db_factory, account_generations, saved_run, change):
    event = EventCreate(
        event_id=uuid4(), impression_id=saved_run.items[0].impression_id, kind="dismissed"
    )
    await send(db_factory, account_generations, saved_run, event)
    body = event.model_dump(exclude_unset=True)
    body.update(change)
    if "kind" in change:
        body.pop("scope", None)
        body.pop("reason", None)
    changed = EventCreate.model_validate(body)
    with pytest.raises(HTTPException) as error:
        await send(db_factory, account_generations, saved_run, changed)
    assert error.value.status_code == 409


async def test_run_impression_conflicts_and_immutable_legacy_context(
    db_factory, account_generations, saved_run, saved_run_factory
):
    from hyperion.models.recommendation_feedback import RecommendationFeedback
    from hyperion.private_api_contract import RunCreate
    from hyperion.recommendation_events.read_model import summarize_outcomes
    from hyperion.recommendation_runs.service import get_run

    event = EventCreate(
        event_id=uuid4(), impression_id=saved_run.items[0].impression_id, kind="dismissed"
    )
    await send(db_factory, account_generations, saved_run, event)
    other = await saved_run_factory(
        request=RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
    )
    with pytest.raises(HTTPException) as mismatch:
        await send(db_factory, account_generations, other, event)
    assert mismatch.value.status_code == 404
    with pytest.raises(HTTPException) as conflict:
        await send(
            db_factory,
            account_generations,
            other,
            event.model_copy(update={"impression_id": other.items[0].impression_id}),
        )
    assert conflict.value.status_code == 409
    async with db_factory.begin() as s:
        for owner in [101, 202]:
            s.add(
                RecommendationFeedback(
                    user_steam_id=owner,
                    app_id=730,
                    mode="similar",
                    rank=7,
                    score=0.12,
                    verdict="legacy",
                    shown_reason="Unverified caller text",
                    user_action="played",
                    feedback_note="original",
                    created_at=AT,
                )
            )
    async with db_factory() as s:
        summary = await summarize_outcomes(
            s, 101, saved_run.run_id, expected_auth_generation=account_generations[101]
        )
        unchanged = await get_run(
            s, 101, saved_run.run_id, expected_auth_generation=account_generations[101]
        )
    assert unchanged == saved_run
    assert summary.this_run_dismissed_app_ids == [730] and summary.reports == []
    assert len(summary.legacy) == 1
    assert summary.legacy[0].shown_reason == "Unverified caller text"
    assert summary.legacy[0].user_action == "played" and summary.legacy[0].rank == 7
    assert (
        summary.legacy[0].verified is False
        and summary.legacy[0].provenance == "legacy_client_report"
    )
    assert "run_id" not in summary.legacy[0].model_dump()


@pytest.mark.parametrize("zone", [None, "Unknown/Unavailable"])
def test_unavailable_timezone_uses_utc(zone):
    from hyperion.recommendation_events.service import next_midnight

    assert next_midnight(AT, zone) == datetime(2026, 10, 16, tzinfo=UTC)


async def test_replay_has_no_activity_and_this_run_is_not_global(
    db_factory, account_generations, saved_run
):
    from hyperion.recommendation_events.service import get_active_dismissals

    event = EventCreate(
        event_id=uuid4(), impression_id=saved_run.items[0].impression_id, kind="dismissed"
    )
    await send(db_factory, account_generations, saved_run, event)
    await send(db_factory, account_generations, saved_run, event, at=AT + timedelta(hours=1))
    async with db_factory() as s:
        active = await get_active_dismissals(
            s, 101, AT, expected_auth_generation=account_generations[101]
        )
        assert active.app_ids == frozenset()
        assert (await s.get(User, 101)).last_active_at == AT
        versions = await s.get(UserDataVersion, 101)
        assert (versions.feedback_revision, versions.state_revision) == (0, 0)


async def test_summary_counts_unique_client_visibility_separately(
    db_factory, account_generations, saved_run
):
    from hyperion.recommendation_events.read_model import summarize_outcomes

    for kind in [
        "impression_visible",
        "impression_visible",
        "intended_play",
        "started_reported",
        "enjoyed_reported",
        "returned_reported",
    ]:
        await send(
            db_factory,
            account_generations,
            saved_run,
            EventCreate(
                event_id=uuid4(), impression_id=saved_run.items[0].impression_id, kind=kind
            ),
        )
    async with db_factory() as s:
        summary = await summarize_outcomes(
            s, 101, saved_run.run_id, expected_auth_generation=account_generations[101]
        )
    assert summary.issued_count == summary.visible_count == 1
    assert len(summary.events) == 6 and len(summary.intents) == 1 and len(summary.reports) == 3
    assert summary.observations == []
