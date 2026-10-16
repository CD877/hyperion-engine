"""Output size and application allocation are proved independently."""

import json
import os
import tracemalloc

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from hyperion.privacy.service import export_user_data


def resident_bytes():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in ("peak", "working", "qpp", "qp", "qnp", "qn", "page", "peakpage")
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        assert ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(counters), counters.cb
        )
        return counters.working
    from pathlib import Path

    return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")


@pytest.mark.parametrize("megabytes", [32, 128])
async def test_large_export_complete_bounded_chunks_and_memory(
    db_factory, account_generations, tmp_path, megabytes
):
    # Build values on PostgreSQL so fixture allocation cannot fake the memory result.
    async with db_factory.begin() as db:
        await db.execute(
            text("""INSERT INTO excluded_games(steam_id,app_id,notes)
            SELECT 101,n,repeat('z',1048576) FROM generate_series(1,:count) n"""),
            {"count": megabytes},
        )
    tracemalloc.start()
    baseline_rss = resident_bytes()
    peak_rss = baseline_rss
    output = tmp_path / "export.json"
    total = 0
    maximum = 0
    with output.open("wb") as file:
        async with export_user_data(
            db_factory, 101, expected_auth_generation=account_generations[101]
        ) as stream:
            async for chunk in stream:
                maximum = max(maximum, len(chunk))
                peak_rss = max(peak_rss, resident_bytes())
                total += len(chunk)
                file.write(chunk)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(
        f"export_megabytes={megabytes} bytes={total} peak_python_bytes={peak} max_chunk={maximum}"
    )
    assert total > megabytes * 1024 * 1024
    assert maximum <= 65536
    assert peak < 16 * 1024 * 1024
    assert peak_rss - baseline_rss < 32 * 1024 * 1024
    print(f"rss_growth_bytes={peak_rss - baseline_rss}")
    # Parsing is a separate postmeasurement correctness check, not the streaming sink.
    with output.open() as file:
        data = json.load(file)
    assert len(data["excluded_games"]) == megabytes
    assert data["excluded_games"][-1]["app_id"] == megabytes
    assert all(len(row["notes"]) == 1048576 for row in data["excluded_games"])


async def test_single_oversize_row_and_snapshot_consistency(
    db_factory, account_generations, tmp_path
):
    async with db_factory.begin() as db:
        await db.execute(
            text(
                "INSERT INTO excluded_games(steam_id,app_id,notes) "
                "VALUES(101,1,repeat('x',33554432))"
            )
        )
    tracemalloc.start()
    size = 0
    async with export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        async with db_factory.begin() as db:
            await db.execute(text("UPDATE excluded_games SET notes='changed' WHERE steam_id=101"))
        async for chunk in stream:
            size += len(chunk)
            assert b"changed" not in chunk
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert size > 33554432 and peak < 16 * 1024 * 1024


async def test_admission_and_cancel_release_transaction(db_factory, account_generations):
    async with export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        await anext(stream)
        with pytest.raises(HTTPException) as exc:
            async with export_user_data(
                db_factory, 202, expected_auth_generation=account_generations[202]
            ):
                pass
        assert exc.value.status_code == 503
    # Early close must release the global admission lock and account row lock.
    async with export_user_data(
        db_factory, 202, expected_auth_generation=account_generations[202]
    ) as stream:
        assert await anext(stream)


@pytest.mark.parametrize("failure", ["timeout", "cancel", "sql"])
async def test_stream_failures_release_admission(
    db_factory, account_generations, monkeypatch, failure
):
    import asyncio

    from sqlalchemy.exc import DBAPIError

    from hyperion.privacy import service

    deadline = None
    if failure == "timeout":
        original_timeout = asyncio.timeout

        def capture_deadline(seconds):
            nonlocal deadline
            result = original_timeout(seconds)
            if seconds == service.EXPORT_SECONDS:
                deadline = result
            return result

        monkeypatch.setattr(asyncio, "timeout", capture_deadline)
    expected = {"timeout": TimeoutError, "cancel": asyncio.CancelledError, "sql": DBAPIError}[
        failure
    ]
    with pytest.raises(expected):
        async with export_user_data(
            db_factory, 101, expected_auth_generation=account_generations[101]
        ) as stream:
            await anext(stream)
            if failure == "timeout":
                # Expire the real total deadline only after acquisition and the
                # first byte; host speed cannot move this into the pre-header case.
                assert deadline is not None
                deadline.reschedule(asyncio.get_running_loop().time())
                await asyncio.Event().wait()
            elif failure == "cancel":
                raise asyncio.CancelledError()
            else:
                # Corrupt only this test's static selection to provoke a real SQL error.
                with monkeypatch.context() as patch:
                    from hyperion.privacy import tables

                    patch.setattr(
                        service, "EXPORT_COLUMNS", {"missing_export_table": ("steam_id",)}
                    )
                    patch.setattr(tables, "EXPORT_KEYS", {"missing_export_table": ("steam_id",)})
                    async for _ in stream:
                        pass
    monkeypatch.setattr(service, "EXPORT_SECONDS", 300)
    async with export_user_data(
        db_factory, 202, expected_auth_generation=account_generations[202]
    ) as stream:
        assert await anext(stream)
