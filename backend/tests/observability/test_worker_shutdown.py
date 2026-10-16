"""Worker signal requests finish the current slice and prevent another claim."""

import asyncio
import signal
from contextlib import asynccontextmanager

import pytest

from hyperion.sync import __main__ as worker


@pytest.mark.parametrize("phase", ["idle", "active", "before_claim"])
async def test_sigterm_wakes_idle_or_finishes_current_slice(monkeypatch, phase):
    loop = asyncio.get_running_loop()
    handlers = {}
    removed = []
    events = []
    monkeypatch.setattr(
        loop, "add_signal_handler", lambda sig, callback: handlers.update({sig: callback})
    )
    monkeypatch.setattr(loop, "remove_signal_handler", lambda sig: removed.append(sig))

    @asynccontextmanager
    async def session():
        yield None

    class Factory:
        def __call__(self):
            return session()

        def begin(self):
            return session()

    async def noop(*args):
        pass

    async def close():
        events.append("disposed")

    async def claim(*args):
        assert "claimed" not in events, "worker claimed again after stop request"
        events.append("claimed")
        assert phase != "before_claim", "worker claimed after a stop during maintenance"
        if phase == "idle":
            loop.call_soon(handlers[signal.SIGTERM])
        return object() if phase == "active" else None

    async def tick(*args):
        if phase == "before_claim":
            handlers[signal.SIGTERM]()

    async def perform(job):
        events.append("started")
        handlers[signal.SIGTERM]()
        await asyncio.sleep(0)
        events.append("finished")

    monkeypatch.setattr(worker, "get_sessionmaker", Factory)
    monkeypatch.setattr(worker, "monotonic", lambda: 0.0)
    monkeypatch.setattr(worker, "claim_job", claim)
    monkeypatch.setattr(worker, "scheduler_tick", tick)
    monkeypatch.setattr(worker, "run_claimed_job", perform)
    monkeypatch.setattr(worker, "close_redis", close)
    monkeypatch.setattr(worker, "dispose_engine", close)
    monkeypatch.setattr("hyperion.privacy.service.reconcile_erasure", noop)
    monkeypatch.setattr("hyperion.privacy.retention.prune_expired_data", noop)
    monkeypatch.setattr("hyperion.auth.session.prune_stale_sessions", noop)
    monkeypatch.setattr("hyperion.redis_client.get_redis", lambda: None)
    await asyncio.wait_for(worker.run_worker(), timeout=3)
    expected = {
        "active": ["claimed", "started", "finished"],
        "idle": ["claimed"],
        "before_claim": [],
    }
    assert events == expected[phase] + ["disposed", "disposed"]
    assert removed == [signal.SIGTERM, signal.SIGINT]
