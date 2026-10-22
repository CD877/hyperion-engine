"""Pure synthetic provider contract; no service or journal initialization."""

import pytest


@pytest.fixture(scope="session", autouse=True)
def private_erasure_journals():
    yield


async def test_provider_121_owned_identities_and_no_fabricated_achievements():
    from tests.e2e_workflows import FixtureProvider, WorkflowState

    state = WorkflowState()
    provider = FixtureProvider(state)
    rows = await provider.get_owned_games(76561198000001001)
    assert len(rows) == len({row.app_id for row in rows}) == 121
    assert all(row.steam_id == 76561198000001001 for row in rows)
    assert await provider.get_player_achievements(76561198000001001, rows[0].app_id) == []


async def test_provider_blocked_never_becomes_empty_membership():
    from hyperion.ingestion.errors import ProviderBlocked
    from tests.e2e_workflows import FixtureProvider, WorkflowState

    state = WorkflowState()
    state.scenario = "blocked"
    with pytest.raises(ProviderBlocked):
        await FixtureProvider(state).get_owned_games(76561198000001001)


def test_actual_worker_import_through_public_ingestion_package():
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import hyperion.ingestion; "
            "from hyperion.sync.worker import run_claimed_job; assert callable(run_claimed_job)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


async def test_unexpected_worker_import_failure_is_visible_without_exception_content():
    import asyncio

    from tests.e2e_workflows import WorkflowState

    state = WorkflowState()
    state.enabled = True

    async def broken_worker():
        raise ImportError("synthetic-sensitive-detail-must-not-be-exported")

    task = asyncio.create_task(broken_worker())
    task.add_done_callback(state._worker_finished)
    await asyncio.gather(task, return_exceptions=True)
    assert state.worker_error == "ImportError"
    assert not state.enabled
    assert "sensitive" not in state.worker_error


def test_failure_summary_retains_driver_class_without_exception_credentials():
    import json

    from tests.e2e_runner import summarize_request_errors

    record = {
        "event": "request.error",
        "path": "/__test/workflow/reset",
        "error_type": "DBAPIError",
        "exception": (
            "asyncpg.exceptions.DeadlockDetectedError WinError 10055 Cookie=synthetic-private-value"
        ),
        "headers": {"Cookie": "synthetic-private-value"},
        "body": "synthetic-private-value",
    }
    summary = summarize_request_errors("not JSON\n" + json.dumps(record))
    assert summary == [
        {
            "route": "/__test/workflow/reset",
            "type": "DBAPIError",
            "driver_classes": ["DeadlockDetectedError"],
            "win_errors": ["10055"],
        }
    ]
    assert "synthetic-private-value" not in json.dumps(summary)


class _Orig(Exception):
    def __init__(self, sqlstate):
        super().__init__(sqlstate)
        self.sqlstate = sqlstate


async def test_reset_truncate_retries_only_deadlocks():
    from sqlalchemy.exc import DBAPIError

    from tests.e2e_workflows import WorkflowState

    calls = []

    async def deadlock_once(engine, target):
        calls.append(1)
        if len(calls) == 1:
            raise DBAPIError("TRUNCATE", None, _Orig("40P01"))

    await WorkflowState._truncate_with_retry(deadlock_once, None, None)
    assert len(calls) == 2

    async def other_failure(engine, target):
        calls.append(1)
        raise DBAPIError("TRUNCATE", None, _Orig("42P01"))

    calls.clear()
    with pytest.raises(DBAPIError):
        await WorkflowState._truncate_with_retry(other_failure, None, None)
    assert len(calls) == 1
