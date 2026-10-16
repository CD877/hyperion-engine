"""Append-only mirrored intent log. Filesystem durability is not off-host recovery.

Initialization and repair are explicit operator operations. Normal access requires
identical complete histories. Unknown bytes, missing files and failed flushes quarantine.
"""

from __future__ import annotations

import asyncio
import json
import os
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException


class JournalUnavailable(HTTPException):
    def __init__(self) -> None:
        super().__init__(503, detail={"code": "privacy_unavailable"})


def _windows_acl(path: Path, *, initialize: bool = False) -> None:
    # Literal path arrives through environment, never interpolated shell code.
    script = """
$ErrorActionPreference='Stop'
$p=$env:HYPERION_ACL_PATH
$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User
if ($env:HYPERION_ACL_INIT -eq '1') {
  $acl=New-Object System.Security.AccessControl.DirectorySecurity
  $acl.SetOwner($sid)
  $acl.SetAccessRuleProtection($true,$false)
  $args=@($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
  $rule=New-Object System.Security.AccessControl.FileSystemAccessRule -ArgumentList $args
  $acl.AddAccessRule($rule)
  [System.IO.Directory]::SetAccessControl($p,$acl)
}
if ([System.IO.Directory]::Exists($p)) {
  $a=[System.IO.Directory]::GetAccessControl($p)
} else {
  $a=[System.IO.File]::GetAccessControl($p)
}
if ($a.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) { exit 2 }
foreach($r in $a.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier])) {
  if ($r.AccessControlType -eq 'Allow' -and $r.IdentityReference.Value -ne $sid.Value) { exit 3 }
}
"""
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env={
            **os.environ,
            "HYPERION_ACL_PATH": str(path),
            "HYPERION_ACL_INIT": "1" if initialize else "0",
        },
        capture_output=True,
        timeout=15,
        check=False,
    )
    if result.returncode:
        raise JournalUnavailable()


def _private(path: Path, *, directory: bool = False) -> None:
    info = path.lstat()
    if path.is_symlink() or path.is_junction():
        raise JournalUnavailable()
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise JournalUnavailable()
    if sys.platform != "win32" and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise JournalUnavailable()


def _sync_directory(path: Path) -> None:
    if sys.platform != "win32":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    # Windows initialization requires existing durable storage; _commit/fsync
    # flushes each created file. Q2 qualifies host/power-loss recovery separately.


def append_durable(path: Path, data: bytes) -> None:
    fd = os.open(
        path, os.O_WRONLY | os.O_APPEND | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        remaining = memoryview(data)
        while remaining:
            written = os.write(fd, remaining)
            if written <= 0:
                raise OSError("short journal write")
            remaining = remaining[written:]
        os.fsync(fd)
    finally:
        os.close(fd)


def _records(path: Path, limit: int | None = None) -> Iterator[tuple[UUID, bytes]]:
    with path.open("rb") as stream:
        while limit is None or stream.tell() < limit:
            line = stream.readline(257)
            if not line:
                if limit is not None and stream.tell() < limit:
                    raise JournalUnavailable()
                break
            if len(line) > 256 or not line.endswith(b"\n"):
                raise JournalUnavailable()
            try:
                value = json.loads(line)
                generation = UUID(value["generation"])
                stamp = datetime.fromisoformat(value["requested_at"])
                offset = stamp.utcoffset()
                if offset is None or offset.total_seconds() != 0:
                    raise ValueError()
                if line != _record(generation, stamp):
                    raise ValueError()
            except (ValueError, KeyError, TypeError, AttributeError):
                raise JournalUnavailable() from None
            yield generation, line


def _record(generation: UUID, now: datetime) -> bytes:
    if now.utcoffset() is None:
        raise ValueError("aware UTC time required")
    return (
        json.dumps(
            {"generation": str(generation), "requested_at": now.astimezone(UTC).isoformat()},
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


class Journal:
    def __init__(self, primary: Path, copy: Path) -> None:
        self.primary, self.copy = primary.absolute(), copy.absolute()
        self.lock = self.primary.with_name("journal.lock")
        self._qualified = False

    def _paths(self) -> None:
        if self.primary == self.copy or self.primary.parent == self.copy.parent:
            raise JournalUnavailable()
        for path in (self.primary, self.copy):
            # Refuse symlink/junction ancestors, including the file itself.
            for ancestor in (path, *path.parents):
                if ancestor.is_symlink() or ancestor.is_junction():
                    raise JournalUnavailable()
            _private(path.parent, directory=True)
            _private(path)
        _private(self.lock)
        if os.path.samefile(self.primary, self.copy):
            raise JournalUnavailable()
        if sys.platform == "win32" and not self._qualified:
            for path in (self.primary.parent, self.copy.parent, self.primary, self.copy, self.lock):
                _windows_acl(path)
            self._qualified = True

    def initialize(self) -> None:
        """Explicit fresh-store creation only; never overwrite an existing history."""
        if self.primary == self.copy or self.primary.parent == self.copy.parent:
            raise JournalUnavailable()
        try:
            for path in (self.primary, self.copy):
                if path.exists() or path.parent.exists():
                    raise JournalUnavailable()
            for path in (self.primary, self.copy):
                path.parent.mkdir(mode=0o700, parents=False)
                if sys.platform == "win32":
                    _windows_acl(path.parent, initialize=True)
                # parents=False creates exactly one child of an existing mount
                # root. Persist that child's directory entry before any journal
                # file can be admitted, for both configured storage roots.
                _sync_directory(path.parent.parent)
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                _sync_directory(path.parent)
            fd = os.open(self.lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, b"0")
                os.fsync(fd)
            finally:
                os.close(fd)
            _sync_directory(self.primary.parent)
            self.check()
        except (OSError, subprocess.SubprocessError):
            raise JournalUnavailable() from None

    @contextmanager
    def locked(self) -> Iterator[None]:
        try:
            self._paths()
            with self.lock.open("r+b") as lock:
                deadline = time.monotonic() + 5
                while True:
                    try:
                        if sys.platform == "win32":
                            import msvcrt

                            lock.seek(0)
                            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                        else:
                            import fcntl

                            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise JournalUnavailable() from None
                        time.sleep(0.01)
                try:
                    yield
                finally:
                    if sys.platform == "win32":
                        import msvcrt

                        lock.seek(0)
                        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        except (OSError, subprocess.SubprocessError):
            raise JournalUnavailable() from None

    def _matching(self, generation: UUID | None = None) -> bool:
        from itertools import zip_longest

        found = False
        for left, right in zip_longest(_records(self.primary), _records(self.copy)):
            if left is None or right is None or left[1] != right[1]:
                raise JournalUnavailable()
            found |= left[0] == generation
        return found

    def _flush(self) -> None:
        # Visible bytes from an earlier failed fsync are not a durable receipt.
        append_durable(self.primary, b"")
        append_durable(self.copy, b"")

    def check(self) -> None:
        with self.locked():
            self._matching()
            self._flush()

    def contains(self, generation: UUID) -> bool:
        with self.locked():
            found = self._matching(generation)
            self._flush()
            return found

    def append(self, generation: UUID, now: datetime) -> None:
        with self.locked():
            if self._matching(generation):
                self._flush()
                return
            record = _record(generation, now)
            append_durable(self.primary, record)
            append_durable(self.copy, record)

    def repair(self) -> None:
        """Append a validated longer prefix to its shorter mirror; never drop bytes."""
        from itertools import zip_longest

        with self.locked():
            # Fully validate BOTH histories before making changes, bounded memory.
            for path in (self.primary, self.copy):
                for _ in _records(path):
                    pass
            for left, right in zip_longest(_records(self.primary), _records(self.copy)):
                if left is not None and right is not None:
                    if left[1] != right[1]:
                        raise JournalUnavailable()
                elif left is not None:
                    append_durable(self.copy, left[1])
                elif right is not None:
                    append_durable(self.primary, right[1])
            self._matching()
            self._flush()

    def generations(self) -> Iterator[UUID]:
        # Capture a validated prefix; concurrent appends cannot expose half a line.
        with self.locked():
            self._matching()
            self._flush()
            limit = self.primary.stat().st_size
        for generation, _ in _records(self.primary, limit):
            yield generation


@lru_cache(maxsize=8)
def _configured(primary: str, copy: str) -> Journal:
    return Journal(Path(primary), Path(copy))


def get_journal() -> Journal:
    from hyperion.config import get_settings

    settings = get_settings()
    if not settings.erasure_journal_path or not settings.erasure_journal_copy_path:
        raise JournalUnavailable()
    return _configured(settings.erasure_journal_path, settings.erasure_journal_copy_path)


async def check_generation(generation: UUID) -> None:
    if await asyncio.to_thread(get_journal().contains, generation):
        raise HTTPException(401, detail={"code": "account_changed"})
