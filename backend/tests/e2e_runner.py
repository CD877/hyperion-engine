"""Own only generated D0 resources and loopback children, including on failure."""

from __future__ import annotations

import asyncio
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
        candidate = git.parent.parent / "bin/bash.exe"
        if candidate.is_file():
            return str(candidate)
        raise RuntimeError("Explicit Git Bash required")
    return shutil.which("bash") or "bash"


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


def main():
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
    env["PYTHONUNBUFFERED"] = "1"
    bash = bash_path()
    subprocess.run(["docker", "compose", "version"], env=env, check=True)
    state = None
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
            STEAM_OPENID_OP_ENDPOINT="http://127.0.0.1:18000/__test/provider",
            SESSION_COOKIE_SECURE="false",
            STEAM_API_KEY="",
            ANTHROPIC_API_KEY="",
            NEXT_PUBLIC_API_URL="http://127.0.0.1:18000",
            NEXT_TELEMETRY_DISABLED="1",
        )
        os.environ.clear()
        os.environ.update(env)
        from tests.db_fixtures import migrate_test_database, open_test_engine
        from tests.db_guard import parse_test_database

        async def migrate():
            async with open_test_engine(env) as engine:
                await migrate_test_database(engine, parse_test_database(env), "head")

        asyncio.run(migrate())
        import hyperion

        assert Path(hyperion.__file__).resolve().is_relative_to(BACKEND / "src")
        print("Selected source:", hyperion.__file__, flush=True)
        pnpm = shutil.which("pnpm.cmd" if os.name == "nt" else "pnpm")
        if not pnpm:
            raise RuntimeError("pnpm is required")
        subprocess.run([pnpm, "build"], cwd=ROOT / "frontend", env=env, check=True)
        # Logs stay local; browser traces, headers/cookies and storage state are disabled.
        with tempfile.TemporaryDirectory(prefix="hyperion-e2e-") as logs:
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
                        details = (Path(logs) / filename).read_text()[-5000:]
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
            subprocess.run(
                [bash, str(ROOT / "scripts/test-data-down.sh"), state],
                cwd=ROOT,
                env=env,
                check=True,
            )
            print("Generated D0 project removed", flush=True)


if __name__ == "__main__":
    main()
