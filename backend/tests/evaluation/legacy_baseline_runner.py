"""Test-only process boundary for immutable schema0009 SQL contracts.

Requires the exact baseline Git object locally; never fetches network data.
Each invocation owns one temporary clone and a separately guarded D0 target.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE_SHA = "94e5559f1c0a45e275d0f92435c24511aa4da71a"
BACKEND = Path(__file__).resolve().parents[2]
EXPORTER = BACKEND / "evaluation/export_baseline.py"


def load_exporter():
    spec = importlib.util.spec_from_file_location("baseline_export_contract", EXPORTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bash_executable():
    configured = os.environ.get("HYPERION_TEST_BASH")
    if configured:
        return configured
    if os.name == "nt":
        git = shutil.which("git")
        if git:
            for ancestor in Path(git).resolve().parents:
                candidate = ancestor / "bin/bash.exe"
                if candidate.is_file():
                    return str(candidate)
        raise RuntimeError("D0 baseline tests require Git Bash; set HYPERION_TEST_BASH")
    bash = shutil.which("bash")
    if not bash:
        raise RuntimeError("D0 baseline tests require Bash")
    return bash


def run_legacy_sql_cases(repository, temporary_parent):
    repository = Path(repository).resolve()
    temporary_parent = Path(temporary_parent).resolve()
    available = subprocess.run(
        ["git", "-C", str(repository), "cat-file", "-e", SOURCE_SHA + "^{commit}"],
        capture_output=True,
        check=False,
    )
    if available.returncode:
        raise RuntimeError(
            "Required baseline Git object "
            + SOURCE_SHA
            + " is unavailable. Q1 must fetch history containing this exact commit."
        )
    bash = bash_executable()
    temporary_parent.mkdir(parents=True, exist_ok=True)
    generated = Path(tempfile.mkdtemp(prefix="r6a-compat-", dir=temporary_parent)).resolve()
    if generated.parent != temporary_parent:
        raise RuntimeError("Temporary baseline checkout escaped generated root")
    state = None
    secrets = []
    logs = []

    def redact(value):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "<redacted-test-secret>")
        return value

    def run(command, *, env=None, check=True, cwd=repository):
        result = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if check and result.returncode:
            raise RuntimeError(
                redact("Baseline test command failed:\n" + result.stdout + result.stderr)
            )
        return result

    try:
        legacy = generated / "legacy"
        run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(repository), str(legacy)])
        run(["git", "-C", str(legacy), "checkout", "--quiet", "--detach", SOURCE_SHA])
        actual = run(["git", "-C", str(legacy), "rev-parse", "HEAD"]).stdout.strip()
        if actual != SOURCE_SHA:
            raise RuntimeError("Temporary baseline checkout has wrong source SHA")

        provisioned = run([bash, "scripts/test-data-up.sh"])
        state = provisioned.stdout.strip()
        if not state or "\n" in state:
            raise RuntimeError("D0 helper did not return exactly one private state-file path")
        # Decode only the helper's generated allowlist, without printing its values.
        keys = [
            "TEST_DATABASE_URL",
            "DATABASE_URL",
            "TEST_REDIS_URL",
            "REDIS_URL",
            "HYPERION_TEST_RUN_ID",
            "HYPERION_TEST_PROJECT",
            "HYPERION_TEST_SENTINEL",
            "HYPERION_TEST_DB_USER",
            "HYPERION_TEST_DB_PASSWORD",
            "HYPERION_TEST_REDIS_PASSWORD",
        ]
        environment_reader = (
            "import json,os; print(json.dumps({key:os.environ[key] for key in " + repr(keys) + "}))"
        )
        decoded = run(
            [
                bash,
                "-c",
                'set -euo pipefail; source "$1"; shift; exec "$@"',
                "baseline-env",
                state,
                sys.executable,
                "-c",
                environment_reader,
            ]
        )
        generated_env = json.loads(decoded.stdout)
        secrets = [
            generated_env[key]
            for key in (
                "TEST_DATABASE_URL",
                "DATABASE_URL",
                "TEST_REDIS_URL",
                "REDIS_URL",
                "HYPERION_TEST_DB_PASSWORD",
                "HYPERION_TEST_REDIS_PASSWORD",
            )
        ]
        worker_env = dict(os.environ)
        worker_env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        worker_env.update(generated_env)
        worker_env["HYPERION_TEST_MIGRATION_TARGET"] = "0009"
        worker_env["HYPERION_BASELINE_LEGACY_ROOT"] = str(legacy)
        worker_env["HYPERION_BASELINE_TEST_RESULT"] = str(generated / "identity.json")
        worker_env["HYPERION_BASELINE_GENERATED_ROOT"] = str(generated)
        worker_env["PYTHONPATH"] = os.pathsep.join([str(legacy / "backend/src"), str(BACKEND)])
        # No application conftest/current model imports in this fresh interpreter.
        result = run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "pytest_asyncio.plugin",
                str(BACKEND / "tests/evaluation/_baseline_sql_cases.py"),
                "--basetemp",
                str(generated / "pytest"),
                "--confcutdir=" + str(BACKEND / "tests/evaluation"),
                "-p",
                "tests.db_fixtures",
                "-o",
                "pythonpath=" + str(legacy / "backend/src"),
                "-vv",
                "--tb=short",
            ],
            env=worker_env,
            cwd=BACKEND,
            check=False,
        )
        logs.append(result.stdout + result.stderr)
        identity_file = generated / "identity.json"
        identity = json.loads(identity_file.read_text()) if identity_file.is_file() else None
        return {
            "returncode": result.returncode,
            "output": redact("\n".join(logs)),
            "identity": identity,
            "source_sha": actual,
        }
    finally:
        try:
            if state is not None:
                teardown = run([bash, "scripts/test-data-down.sh", state], check=False)
                if teardown.returncode:
                    raise RuntimeError(
                        redact(
                            "D0 baseline target teardown failed:\n"
                            + teardown.stdout
                            + teardown.stderr
                            + "\n"
                            + "\n".join(logs)
                        )
                    )
        finally:
            # Never recursively remove a computed target without checking its final path.
            resolved = generated.resolve()
            if resolved == temporary_parent or not resolved.is_relative_to(temporary_parent):
                raise RuntimeError("Refusing cleanup outside generated temporary root")
            shutil.rmtree(resolved)
