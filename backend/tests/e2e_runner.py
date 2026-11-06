"""Own only generated D0 resources and loopback children, including on failure."""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def check_ports(ports):
    for port in ports:
        with socket.socket() as candidate:
            try:
                candidate.bind(("127.0.0.1", port))
            except OSError:
                raise RuntimeError(f"Required loopback port {port} is occupied") from None


def bash_path():
    if explicit := os.environ.get("HYPERION_TEST_BASH"):
        return explicit
    if os.name == "nt":
        git = Path(shutil.which("git") or "")
        # Git for Windows puts git in cmd\ on a Windows PATH and mingw64\bin\ under Git Bash.
        for root in (git.parent.parent, git.parent.parent.parent):
            candidate = root / "bin/bash.exe"
            if candidate.is_file():
                return str(candidate)
        raise RuntimeError("Explicit Git Bash required")
    return shutil.which("bash") or "bash"


def summarize_request_errors(contents):
    """Keep exception classes/codes for diagnosis, never arbitrary exception content."""
    summaries = []
    for line in contents.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("event") != "request.error":
            continue
        trace = record.get("exception")
        trace = trace if isinstance(trace, str) else ""
        path = record.get("path")
        kind = record.get("error_type")
        summaries.append(
            {
                "route": path
                if isinstance(path, str)
                and path in {"/__test/workflow/reset", "/me/export", "/profile", "/recommend/runs"}
                else "other",
                "type": kind
                if isinstance(kind, str) and re.fullmatch(r"[A-Za-z]{1,80}", kind)
                else "other",
                "driver_classes": sorted(
                    set(re.findall(r"asyncpg\.exceptions\.([A-Za-z]+)", trace))
                ),
                "win_errors": sorted(set(re.findall(r"\bWinError ([0-9]+)", trace))),
            }
        )
    return summaries[-10:]


def wait_ready(url, process):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Owned E2E child exited before readiness; inspect local log")
        try:
            if httpx.get(url, timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError("Owned E2E child readiness timed out")


def read_generated_env(path):
    allowed = {
        "HYPERION_TEST_RUN_ID",
        "HYPERION_TEST_PROJECT",
        "HYPERION_TEST_SENTINEL",
        "HYPERION_TEST_DB_USER",
        "HYPERION_TEST_DB_PASSWORD",
        "HYPERION_TEST_REDIS_PASSWORD",
        "TEST_DATABASE_URL",
        "DATABASE_URL",
        "TEST_REDIS_URL",
        "REDIS_URL",
    }
    result = {}
    for line in Path(path).read_text().splitlines():
        match = re.fullmatch(r"export ([A-Z_]+)='([a-zA-Z0-9_:/+.@-]*)'", line)
        if not match or match[1] not in allowed or match[1] in result:
            raise RuntimeError("Invalid generated disposable test state")
        result[match[1]] = match[2]
    if result.keys() != allowed:
        raise RuntimeError("Incomplete generated disposable test state")
    return result


def validate_journal_scratch(env, target, *, initialized=True):
    """Refuse operator paths; only this exact D0 run's own temporary layout is valid."""
    raw = env.get("HYPERION_E2E_SCRATCH_ROOT", "")
    root = Path(raw)
    if (
        not raw
        or not root.is_absolute()
        or root.parent != Path(tempfile.gettempdir()).resolve()
        or not re.fullmatch(rf"hyperion-e2e-{target.run_id}-[a-z0-9_]{{8}}", root.name)
        or root.is_relative_to(ROOT.resolve())
        or root.resolve() != root
    ):
        raise RuntimeError("Refusing unrelated journal scratch root")
    for path in (root, *root.parents):
        if path.is_symlink() or path.is_junction():
            raise RuntimeError("Refusing linked journal scratch root")
    try:
        identity = json.loads((root / "owner.json").read_text())
    except (OSError, ValueError):
        raise RuntimeError("Missing journal scratch ownership") from None
    if identity != {
        "run": target.run_id,
        "project": target.project,
        "sentinel": "disposable",
        "version": 1,
    }:
        raise RuntimeError("Mismatched journal scratch ownership")
    primary = root / "primary-mount" / "journal" / "intents.jsonl"
    copy = root / "copy-mount" / "journal" / "intents.jsonl"
    for key, expected in (("ERASURE_JOURNAL_PATH", primary), ("ERASURE_JOURNAL_COPY_PATH", copy)):
        configured = Path(env.get(key, ""))
        if (
            not configured.is_absolute()
            or configured != expected
            or configured.resolve() != expected
        ):
            raise RuntimeError("Mismatched test journal path")
    backups = root / "backups"
    if not backups.is_dir() or any(backups.iterdir()):
        raise RuntimeError("Test journal requires a proven empty backup set")
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
            raise RuntimeError("Refusing linked journal scratch contents")
    if initialized:
        from hyperion.privacy.journal import Journal

        Journal(primary, copy).check()
    return root


def configure_journal_scratch(root, env, target):
    """Called only after D0 SQL/Redis verification, with every owned app stopped."""
    identity = {
        "run": target.run_id,
        "project": target.project,
        "sentinel": "disposable",
        "version": 1,
    }
    with (root / "owner.json").open("x") as marker:
        json.dump(identity, marker)
        marker.flush()
        os.fsync(marker.fileno())
    for name in ("primary-mount", "copy-mount", "backups"):
        (root / name).mkdir(mode=0o700)
    env.update(
        HYPERION_E2E_SCRATCH_ROOT=str(root),
        ERASURE_JOURNAL_PATH=str(root / "primary-mount" / "journal" / "intents.jsonl"),
        ERASURE_JOURNAL_COPY_PATH=str(root / "copy-mount" / "journal" / "intents.jsonl"),
    )
    validate_journal_scratch(env, target, initialized=False)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "hyperion.privacy",
            "initialize",
            "--quarantined",
            "--empty-backup-set-confirmed",
        ],
        cwd=BACKEND,
        env=env,
        check=True,
    )
    validate_journal_scratch(env, target)
    assert Path(env["ERASURE_JOURNAL_PATH"]).read_bytes() == b""
    assert Path(env["ERASURE_JOURNAL_COPY_PATH"]).read_bytes() == b""
    print(
        "Own synthetic journals initialized; histories/ACLs validated; backup count=0", flush=True
    )


def cleanup_journal_scratch(root, env, target):
    checked = validate_journal_scratch(env, target, initialized=False)
    if checked != root:
        raise RuntimeError("Refusing unrelated journal scratch cleanup")
    shutil.rmtree(checked)
    if checked.exists():
        raise RuntimeError("Owned journal scratch cleanup incomplete")
    print("Owned journal scratch removed after D0 teardown", flush=True)


def main():
    arguments = sys.argv[1:]
    backend_only = arguments[:1] == ["--backend-only"]
    if backend_only:
        for argument in arguments[1:]:
            selected = (BACKEND / argument.partition("::")[0]).resolve()
            if (
                argument.startswith("-")
                or selected.suffix != ".py"
                or not selected.is_relative_to(BACKEND / "tests")
                or not selected.is_file()
            ):
                raise RuntimeError("Backend selectors require explicit test files or node IDs")
    check_ports([13000, 18000])
    if any(
        path.name != ".env.example"
        for directory in (ROOT, BACKEND, ROOT / "frontend")
        for path in directory.glob(".env*")
    ):
        raise RuntimeError("Refusing dotenv-bearing E2E checkout")
    # Never inherit provider credentials or application settings from the operator.
    allowed = {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "HOME",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "CI",
        "PLAYWRIGHT_BROWSERS_PATH",
        "PNPM_HOME",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "COMMONPROGRAMFILES",
        "PROGRAMDATA",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env["PYTHONPATH"] = os.pathsep.join([str(BACKEND / "src"), str(BACKEND)])
    overlay = ROOT / ".cache" / "q1-runtime"
    if overlay.is_dir():
        env["PYTHONPATH"] += os.pathsep + str(overlay)
        sys.path.append(str(overlay))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    bash = bash_path()
    subprocess.run(["docker", "compose", "version"], env=env, check=True)
    state = None
    scratch = None
    checks = None
    target = None
    children = []
    try:
        output = subprocess.check_output(
            [bash, str(ROOT / "scripts/test-data-up.sh")], cwd=ROOT, env=env, text=True
        )
        state = output.strip()
        if not state or "\n" in state:
            raise RuntimeError("D0 must return exactly one generated state path")
        state_path = state
        if os.name == "nt":
            state_path = subprocess.check_output(
                [bash, "-c", 'cygpath -w -- "$1"', "e2e-state", state], text=True
            ).strip()
        # Match D0 teardown's strict allowlist syntax; never source/eval input.
        env.update(read_generated_env(state_path))
        env.update(
            SESSION_SECRET=secrets.token_urlsafe(48),
            NONCE_SECRET=secrets.token_urlsafe(48),
            CSRF_SECRET=secrets.token_urlsafe(48),
            HYPERION_E2E_TOKEN=secrets.token_urlsafe(32),
            FRONTEND_URL="http://127.0.0.1:13000",
            STEAM_OPENID_REALM="http://127.0.0.1:18000",
            STEAM_OPENID_RETURN_TO="http://127.0.0.1:18000/auth/steam/callback",
            SESSION_COOKIE_SECURE="false",
            STEAM_API_KEY="",
            ANTHROPIC_API_KEY="",
            NEXT_PUBLIC_API_URL="http://127.0.0.1:18000",
            NEXT_TELEMETRY_DISABLED="1",
        )
        if not backend_only:
            env["STEAM_OPENID_OP_ENDPOINT"] = "http://127.0.0.1:18000/__test/provider"
        os.environ.clear()
        os.environ.update(env)
        from tests.db_fixtures import migrate_test_database, open_test_engine
        from tests.db_guard import parse_test_database
        from tests.e2e_provider_app import verify_redis_target

        target = parse_test_database(env)

        async def migrate():
            async with open_test_engine(env) as engine:
                await migrate_test_database(engine, target, "head")
            from redis.asyncio import Redis

            redis_port = urlparse(env["REDIS_URL"]).port
            verify_redis_target(target, redis_port)
            async with Redis.from_url(env["REDIS_URL"]) as redis:
                assert await redis.ping()

        os.environ["PYTHONWARNINGS"] = "error::DeprecationWarning"
        try:
            asyncio.run(migrate())
        finally:
            os.environ.pop("PYTHONWARNINGS", None)
        print(
            "Head migration passed with deprecations treated as errors; D0 SQL/Redis verified",
            flush=True,
        )
        assert not children
        scratch = Path(tempfile.mkdtemp(prefix=f"hyperion-e2e-{target.run_id}-")).resolve()
        print("Owned journal scratch:", scratch, flush=True)
        configure_journal_scratch(scratch, env, target)
        # pytest's tmp_path leaves "<name>current" symlinks inside its basetemp on POSIX
        # (silently skipped on Windows), and the journal scratch refuses any link under it,
        # so the check run gets its own sibling root in the same system temp directory.
        checks = Path(tempfile.mkdtemp(prefix=f"hyperion-e2e-checks-{target.run_id}-")).resolve()
        os.environ.update(env)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--basetemp",
                str(checks),
                "-p",
                "pytest_asyncio.plugin",
                "-p",
                "no:cacheprovider",
                *(
                    arguments[1:]
                    if backend_only
                    else [
                        "tests/test_e2e_isolation.py",
                        "tests/security/test_ratelimit.py",
                        "tests/test_e2e_workflows.py",
                        "tests/test_d0_metadata.py",
                    ]
                ),
            ],
            cwd=BACKEND,
            env=dict(env, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"),
            check=True,
        )
        import hyperion

        assert Path(hyperion.__file__).resolve().is_relative_to(BACKEND / "src")
        print("Selected source:", hyperion.__file__, flush=True)
        print("Runtime interpreter:", sys.executable, flush=True)
        if backend_only:
            return
        pnpm = shutil.which("pnpm.cmd" if os.name == "nt" else "pnpm")
        if not pnpm:
            raise RuntimeError("pnpm is required")
        subprocess.run([pnpm, "build"], cwd=ROOT / "frontend", env=env, check=True)
        # Logs stay local; browser traces, headers/cookies and storage state are disabled.
        with tempfile.TemporaryDirectory(prefix="logs-", dir=scratch) as logs:
            env["HYPERION_E2E_RESULTS_DIR"] = str(Path(logs) / "browser-results")
            with (
                (Path(logs) / "api.log").open("w") as api_log,
                (Path(logs) / "frontend.log").open("w") as front_log,
            ):
                try:
                    children.append(
                        subprocess.Popen(
                            [
                                sys.executable,
                                "-m",
                                "uvicorn",
                                "tests.e2e_provider_app:create_test_app",
                                "--factory",
                                "--host",
                                "127.0.0.1",
                                "--port",
                                "18000",
                                "--no-access-log",
                            ],
                            cwd=BACKEND,
                            env=env,
                            stdout=api_log,
                            stderr=subprocess.STDOUT,
                        )
                    )
                    children.append(
                        subprocess.Popen(
                            [
                                shutil.which("node"),
                                "node_modules/next/dist/bin/next",
                                "start",
                                "--hostname",
                                "127.0.0.1",
                                "--port",
                                "13000",
                            ],
                            cwd=ROOT / "frontend",
                            env=env,
                            stdout=front_log,
                            stderr=subprocess.STDOUT,
                        )
                    )
                    wait_ready("http://127.0.0.1:18000/readyz", children[0])
                    wait_ready("http://127.0.0.1:13000/", children[1])
                    subprocess.run(
                        [pnpm, "test:e2e", *sys.argv[1:]],
                        cwd=ROOT / "frontend",
                        env=env,
                        check=True,
                    )
                except BaseException:
                    for filename in ("api.log", "frontend.log"):
                        contents = (Path(logs) / filename).read_text()
                        if summaries := summarize_request_errors(contents):
                            print("Sanitized request errors:", json.dumps(summaries), flush=True)
                        details = contents[-5000:]
                        for key, value in env.items():
                            if value and any(
                                word in key for word in ("SECRET", "TOKEN", "PASSWORD", "URL")
                            ):
                                details = details.replace(value, "<redacted>")
                        print(details, flush=True)
                    raise
                finally:
                    for process in reversed(children):
                        if process.poll() is None:
                            process.terminate()
                        try:
                            process.wait(timeout=15)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)
                    print("Owned app processes stopped", flush=True)
    finally:
        if state:
            print(
                f"D0 teardown run={env.get('HYPERION_TEST_RUN_ID', 'provisioning-failed')} "
                f"state={state}",
                flush=True,
            )
            subprocess.run(
                [bash, str(ROOT / "scripts/test-data-down.sh"), state],
                cwd=ROOT,
                env=env,
                check=True,
            )
            print("Generated D0 project removed", flush=True)
        if scratch is not None:
            cleanup_journal_scratch(scratch, env, target)
        if checks is not None:
            shutil.rmtree(checks, ignore_errors=True)
            print("Owned pytest scratch removed", flush=True)


if __name__ == "__main__":
    main()
