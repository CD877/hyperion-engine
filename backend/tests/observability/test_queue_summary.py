"""Real SQL queue summaries use the accepted renewable lease, without owner labels."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from hyperion.auth.models import User
from hyperion.models.sync_job import SyncJob


async def test_queue_summary_uses_actual_expired_lease(db_session):
    from hyperion.sync import service

    assert hasattr(service, "operational_summary"), "queue summary missing"
    now = datetime.now(UTC)
    for number, (status, delta) in enumerate(
        (("queued", None), ("running", -1), ("running", 60), ("failed", None)), 1
    ):
        generation = uuid4()
        db_session.add(User(steam_id=number, auth_generation=generation))
        await db_session.flush()
        db_session.add(
            SyncJob(
                steam_id=number,
                auth_generation=generation,
                status=status,
                snapshot_at=now,
                requested_at=now - timedelta(seconds=90),
                available_at=now,
                attempt_count=2,
                lease_until=now + timedelta(seconds=delta) if delta is not None else None,
            )
        )
    await db_session.flush()
    summary = await service.operational_summary(db_session, now)
    assert summary["queued"] == 1
    assert summary["running"] == 2
    assert summary["failed"] == 1
    assert summary["stalled"] == 1
    assert summary["oldest_queued_seconds"] == 90
    assert "steam_id" not in summary and "user_ref" not in summary
