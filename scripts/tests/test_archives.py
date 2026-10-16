"""Exercise archive boundaries against a controlled Docker CLI (no real targets)."""

import gzip
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASH = r"C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else "bash"


class ArchiveSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hyperion-archive-test-")
        self.folder = Path(self.temp.name)
        self.log = self.folder / "docker-calls"
        docker = self.folder / "docker"
        docker.write_text(
            """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$Q2_DOCKER_LOG"
case "$1" in
inspect)
  if [[ "$*" == *'com.docker.compose.project'* ]]; then printf 'fixture-project postgres true\\n'; else printf 'true\\n'; fi ;;
exec)
  case "$*" in
  *"SELECT current_database()"*) printf 'fixture|fixture_role\\n' ;;
  *"SELECT count("*|*"SELECT COUNT("*)
    [[ "${Q2_SQL_FAIL:-0}" == 0 ]] || exit 42
    printf '%s\\n' "${Q2_TABLES:-0}" ;;
  *"gunzip -c"*) exit 0 ;;
  *) exit 0 ;;
  esac ;;
*) exit 0 ;;
esac
""",
            encoding="utf-8",
        )
        docker.chmod(0o700)
        self.env = {
            **os.environ,
            "PATH": str(self.folder) + os.pathsep + os.environ["PATH"],
            "Q2_DOCKER_LOG": str(self.log),
        }
        self.scripts = Path(os.environ.get("Q2_ARCHIVE_SCRIPTS", str(ROOT / "scripts")))

    def tearDown(self):
        self.temp.cleanup()

    def run_script(self, script, args=(), **env):
        return subprocess.run(
            [
                BASH,
                str(self.scripts / script),
                "--container",
                "fixture-pg",
                "--project",
                "fixture-project",
                "--database",
                "fixture",
                "--user",
                "fixture_role",
                *args,
            ],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_paths_rejected_before_docker(self):
        for candidate in (
            "../escape.sql.gz",
            "/backups/file.sql.gz",
            "nested/file.sql.gz",
            "a..b.sql.gz",
        ):
            self.log.unlink(missing_ok=True)
            result = self.run_script("restore.sh", ["--file", candidate])
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.log.exists(), "unsafe filename reached Docker")

    def test_force_never_bypasses_confirmation(self):
        result = self.run_script(
            "restore.sh", ["--file", "fixture.sql.gz"], FORCE="1", Q2_TABLES="4"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("gunzip -c", self.log.read_text() if self.log.exists() else "")

    def test_table_check_failure_is_fatal(self):
        result = self.run_script(
            "restore.sh", ["--file", "fixture.sql.gz"], Q2_SQL_FAIL="1"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("gunzip -c", self.log.read_text())

    def test_nonempty_requires_exact_target_confirmation(self):
        for confirm, good in (
            ("", False),
            ("wrong", False),
            ("fixture-project/fixture-pg/fixture", True),
        ):
            self.log.unlink(missing_ok=True)
            args = ["--file", "fixture.sql.gz"]
            if confirm:
                args.extend(["--confirm-nonempty", confirm])
            result = self.run_script("restore.sh", args, Q2_TABLES="4")
            self.assertEqual(result.returncode == 0, good, result.stderr)
            if good:
                self.assertIn("bash -euo pipefail -c gunzip", self.log.read_text())

    def test_concurrent_backup_publishes_one_archive_without_removing_other_partial(
        self,
    ):
        source = (self.scripts / "backup.sh").read_text()
        inner = source.split(" bash -euo pipefail -c '", 1)[1].rsplit("\n'\n", 1)[0]
        inner = inner.replace("'\\''", "'").replace("/backups", '"$Q2_ARCHIVE_ROOT"')
        folder = str(self.folder)
        if os.name == "nt":
            folder = subprocess.check_output(
                [BASH, "-c", 'cygpath -u -- "$1"', "path", folder], text=True
            ).strip()
        # Both real shell executions pass their initial checks before either dump.
        # This is deterministic scheduling, not a mocked gzip/ln/mv implementation.
        barrier = r"""
set -euo pipefail
umask() {
  builtin umask "$@"
  touch "$Q2_ARCHIVE_ROOT/barrier-$BASHPID"
  for i in {1..200}; do
    count=$(find "$Q2_ARCHIVE_ROOT" -name 'barrier-*' | wc -l)
    [[ "$count" == 2 ]] && return 0
    sleep .01
  done
  return 99
}
pg_dump() { sleep .15; printf 'CREATE TABLE synthetic_archive(id int);\n'; }
"""
        env = {
            **self.env,
            "Q2_ARCHIVE_ROOT": folder,
            "BACKUP_FILE": folder + "/concurrent.sql.gz",
            "TARGET_DB": "fixture",
            "TARGET_USER": "fixture_role",
        }
        processes = [
            subprocess.Popen(
                [BASH, "-c", barrier + inner],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(2)
        ]
        outputs = [process.communicate(timeout=10) for process in processes]
        self.assertEqual(
            sorted(process.returncode for process in processes), [0, 1], outputs
        )
        self.assertIn(
            b"CREATE TABLE synthetic_archive",
            gzip.decompress((self.folder / "concurrent.sql.gz").read_bytes()),
        )
        self.assertEqual(list(self.folder.glob("concurrent.sql.gz.partial*")), [])

    def test_empty_latest_fails_but_unselected_listing_succeeds(self):
        result = self.run_script("restore.sh", ["--latest"])
        self.assertNotEqual(
            result.returncode, 0, "explicit latest silently became a listing"
        )
        self.assertNotIn("gunzip -c", self.log.read_text())
        self.log.unlink()
        listed = self.run_script("restore.sh")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertNotIn("gunzip -c", self.log.read_text())

    def test_dry_run_never_dumps_or_restores(self):
        for script in ("backup.sh", "restore.sh"):
            self.log.unlink(missing_ok=True)
            result = self.run_script(script, ["--dry-run"])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("pg_dump", self.log.read_text())
            self.assertNotIn("gunzip", self.log.read_text())


if __name__ == "__main__":
    unittest.main()
