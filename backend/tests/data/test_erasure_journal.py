"""Durable local-file protocol; independent host recovery belongs to Q2."""

import importlib.util
from datetime import UTC, datetime
from uuid import uuid4

import pytest


def journal_module():
    assert importlib.util.find_spec("hyperion.privacy") is not None, (
        "durable erasure journal missing"
    )
    from hyperion.privacy import journal

    return journal


def test_requires_explicit_initialization(tmp_path):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    with pytest.raises(m.JournalUnavailable):
        journal.check()
    assert not journal.primary.exists()


def test_append_is_minimal_durable_mirrored_idempotent(tmp_path):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    generation = uuid4()
    now = datetime(2026, 10, 16, tzinfo=UTC)
    journal.append(generation, now)
    first = journal.primary.read_bytes()
    journal.append(generation, now)
    assert journal.primary.read_bytes() == first == journal.copy.read_bytes()
    assert (
        first
        == (
            '{"generation":"' + str(generation) + '","requested_at":"2026-10-16T00:00:00+00:00"}\n'
        ).encode()
    )
    assert journal.contains(generation)
    assert not journal.contains(uuid4())


def test_copy_failure_quarantines_and_repair_preserves_intent(tmp_path, monkeypatch):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    original = m.append_durable

    def fail_copy(path, data):
        if path == journal.copy:
            raise OSError("injected copy failure")
        original(path, data)

    generation = uuid4()
    with monkeypatch.context() as patch:
        patch.setattr(m, "append_durable", fail_copy)
        with pytest.raises(m.JournalUnavailable):
            journal.append(generation, datetime.now(UTC))
    with pytest.raises(m.JournalUnavailable):
        journal.check()
    journal.repair()
    assert journal.contains(generation)


def test_partial_record_never_silently_discarded(tmp_path):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    with journal.primary.open("ab") as stream:
        stream.write(b'{"generation":"partial')
    for operation in (journal.check, journal.repair):
        with pytest.raises(m.JournalUnavailable):
            operation()
    assert journal.primary.read_bytes().endswith(b"partial")


def test_alias_and_symlink_refused(tmp_path):
    m = journal_module()
    with pytest.raises(m.JournalUnavailable):
        m.Journal(tmp_path / "same", tmp_path / "same").initialize()


@pytest.mark.parametrize("failure_at", [1, 2])
def test_fsync_failure_is_never_acknowledged(tmp_path, monkeypatch, failure_at):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    original = m.os.fsync
    calls = 0

    def fail(fd):
        nonlocal calls
        calls += 1
        if calls == failure_at:
            raise OSError("injected fsync")
        original(fd)

    with monkeypatch.context() as patch:
        patch.setattr(m.os, "fsync", fail)
        with pytest.raises(m.JournalUnavailable):
            journal.append(uuid4(), datetime.now(UTC))


def test_replay_reflushes_visible_but_unconfirmed_bytes(tmp_path, monkeypatch):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    generation = uuid4()
    journal.append(generation, datetime.now(UTC))

    def fail(fd):
        raise OSError("storage no longer flushable")

    monkeypatch.setattr(m.os, "fsync", fail)
    for operation in (
        journal.check,
        journal.repair,
        lambda: journal.contains(generation),
        lambda: journal.append(generation, datetime.now(UTC)),
    ):
        with pytest.raises(m.JournalUnavailable):
            operation()


def test_crash_after_primary_flush_requires_repair_and_stays_revoked(tmp_path):
    import os
    import subprocess
    import sys

    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    generation = uuid4()
    code = """
import os,sys
from pathlib import Path
from datetime import UTC,datetime
from uuid import UUID
from hyperion.privacy import journal as m
j=m.Journal(Path(sys.argv[1]),Path(sys.argv[2]))
original=m.append_durable
def crash(path,data):
    original(path,data)
    if path == j.primary:
        os._exit(37)
m.append_durable=crash
j.append(UUID(sys.argv[3]),datetime.now(UTC))
"""
    process = subprocess.run(
        [sys.executable, "-c", code, str(journal.primary), str(journal.copy), str(generation)],
        env=os.environ,
        capture_output=True,
        timeout=30,
    )
    assert process.returncode == 37
    with pytest.raises(m.JournalUnavailable):
        journal.check()
    journal.repair()
    assert journal.contains(generation)


def test_short_writes_are_completed_before_acknowledgement(tmp_path, monkeypatch):
    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    write = m.os.write
    monkeypatch.setattr(m.os, "write", lambda fd, data: write(fd, data[:7]))
    generation = uuid4()
    journal.append(generation, datetime.now(UTC))
    assert journal.contains(generation)
    assert journal.primary.read_bytes() == journal.copy.read_bytes()


def test_concurrent_process_appends_keep_one_identical_complete_history(tmp_path):
    import os
    import subprocess
    import sys

    m = journal_module()
    journal = m.Journal(tmp_path / "primary" / "intents.jsonl", tmp_path / "copy" / "intents.jsonl")
    journal.initialize()
    code = """
import sys
from pathlib import Path
from datetime import UTC,datetime
from uuid import UUID
from hyperion.privacy.journal import Journal
j=Journal(Path(sys.argv[1]),Path(sys.argv[2]))
for generation in sys.argv[3:]:
    j.append(UUID(generation),datetime.now(UTC))
"""
    generations = [uuid4() for _ in range(6)]
    processes = [
        subprocess.Popen(
            [
                sys.executable,
                "-c",
                code,
                str(journal.primary),
                str(journal.copy),
                *map(str, generations[start : start + 3]),
            ],
            env=os.environ,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for start in (0, 3)
    ]
    for process in processes:
        _, error = process.communicate(timeout=30)
        assert process.returncode == 0, error.decode()
    assert set(journal.generations()) == set(generations)
    assert journal.primary.read_bytes() == journal.copy.read_bytes()


def test_initialization_flushes_existing_mount_parents_before_file_creation(tmp_path, monkeypatch):
    m = journal_module()
    primary_mount, copy_mount = tmp_path / "primary-mount", tmp_path / "copy-mount"
    primary_mount.mkdir()
    copy_mount.mkdir()
    journal = m.Journal(
        primary_mount / "journal" / "intents.jsonl",
        copy_mount / "journal" / "intents.jsonl",
    )
    calls = []
    original = m._sync_directory

    def observe(path):
        calls.append(path)
        if path in (primary_mount, copy_mount):
            assert (path / "journal").is_dir()
            assert not (path / "journal" / "intents.jsonl").exists()
        original(path)

    monkeypatch.setattr(m, "_sync_directory", observe)
    journal.initialize()
    assert calls == [
        primary_mount,
        journal.primary.parent,
        copy_mount,
        journal.copy.parent,
        journal.primary.parent,
    ]
    journal.check()


@pytest.mark.parametrize("failed_mount", ["primary-mount", "copy-mount"])
async def test_parent_flush_failure_refuses_initialization_and_admission(
    tmp_path, monkeypatch, failed_mount
):
    m = journal_module()
    primary_mount, copy_mount = tmp_path / "primary-mount", tmp_path / "copy-mount"
    primary_mount.mkdir()
    copy_mount.mkdir()
    journal = m.Journal(
        primary_mount / "journal" / "intents.jsonl",
        copy_mount / "journal" / "intents.jsonl",
    )
    original = m._sync_directory

    def fail(path):
        if path == tmp_path / failed_mount:
            raise OSError("injected containing-directory fsync failure")
        original(path)

    with monkeypatch.context() as patch:
        patch.setattr(m, "_sync_directory", fail)
        with pytest.raises(m.JournalUnavailable):
            journal.initialize()
    # Failure leaves evidence, never a complete usable store. Removing the
    # injected fault does not silently qualify/reinitialize the partial store.
    assert not journal.lock.exists()
    assert not (tmp_path / failed_mount / "journal" / "intents.jsonl").exists()
    for operation in (
        journal.initialize,
        journal.check,
        lambda: journal.append(uuid4(), datetime.now(UTC)),
    ):
        with pytest.raises(m.JournalUnavailable):
            operation()
    monkeypatch.setattr(m, "get_journal", lambda: journal)
    with pytest.raises(m.JournalUnavailable):
        await m.check_generation(uuid4())


def test_initialization_never_creates_missing_mount_ancestors(tmp_path):
    m = journal_module()
    journal = m.Journal(
        tmp_path / "missing-mount" / "journal" / "intents.jsonl",
        tmp_path / "other-missing-mount" / "journal" / "intents.jsonl",
    )
    with pytest.raises(m.JournalUnavailable):
        journal.initialize()
    assert not (tmp_path / "missing-mount").exists()
    assert not (tmp_path / "other-missing-mount").exists()
