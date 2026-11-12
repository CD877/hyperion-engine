"""Keep a guarded disposable stack up for an interactive browser walk.

Mirrors tests/e2e_runner.py (D0 SQL+Redis, head migration, journal scratch, mock Steam
sign-in, built frontend) but skips the pytest/Playwright suites and waits for a stop file.
Owns only generated D0 resources and loopback children on 13000/18000.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ["BC_ROOT"]).resolve()
BACKEND = ROOT / "backend"
sys.path[:0] = [str(BACKEND / "src"), str(BACKEND), str(HERE)]
os.environ["PYTHONPATH"] = os.pathsep.join([str(BACKEND / "src"), str(BACKEND), str(HERE)])

from tests import e2e_runner as r  # noqa: E402

STOP = HERE / "STOP"
STATE_OUT = HERE / "stack.json"


def main():
    r.check_ports([13000, 18000])
    if any(
        p.name != ".env.example"
        for d in (ROOT, BACKEND, ROOT / "frontend")
        for p in d.glob(".env*")
    ):
        raise RuntimeError("Refusing dotenv-bearing checkout")
    allowed = {
        "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME",
        "USERPROFILE", "LOCALAPPDATA", "APPDATA", "DOCKER_HOST", "DOCKER_CONTEXT", "CI",
        "PLAYWRIGHT_BROWSERS_PATH", "PNPM_HOME", "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES",
        "PROGRAMDATA",
    }  # fmt: skip
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env["PYTHONPATH"] = os.environ["PYTHONPATH"]
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    bash = r.bash_path()
    subprocess.run(["docker", "compose", "version"], env=env, check=True)
    state = scratch = target = None
    children = []
    try:
        state = subprocess.check_output(
            [bash, str(ROOT / "scripts/test-data-up.sh")], cwd=ROOT, env=env, text=True
        ).strip()
        if not state or "\n" in state:
            raise RuntimeError("D0 must return exactly one generated state path")
        state_path = subprocess.check_output(
            [bash, "-c", 'cygpath -w -- "$1"', "bc-state", state], text=True
        ).strip()
        env.update(r.read_generated_env(state_path))
        token = secrets.token_urlsafe(32)
        env.update(
            SESSION_SECRET=secrets.token_urlsafe(48),
            NONCE_SECRET=secrets.token_urlsafe(48),
            CSRF_SECRET=secrets.token_urlsafe(48),
            HYPERION_E2E_TOKEN=token,
            FRONTEND_URL="http://127.0.0.1:13000",
            STEAM_OPENID_REALM="http://127.0.0.1:18000",
            STEAM_OPENID_RETURN_TO="http://127.0.0.1:18000/auth/steam/callback",
            SESSION_COOKIE_SECURE="false",
            STEAM_API_KEY="",
            ANTHROPIC_API_KEY="",
            NEXT_PUBLIC_API_URL="http://127.0.0.1:18000",
            NEXT_TELEMETRY_DISABLED="1",
            STEAM_OPENID_OP_ENDPOINT="http://127.0.0.1:18000/__test/provider",
        )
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

            verify_redis_target(target, urlparse(env["REDIS_URL"]).port)
            async with Redis.from_url(env["REDIS_URL"]) as redis:
                assert await redis.ping()

        asyncio.run(migrate())
        print("Head migration applied to the disposable database only", flush=True)
        scratch = Path(tempfile.mkdtemp(prefix=f"hyperion-e2e-{target.run_id}-")).resolve()
        r.configure_journal_scratch(scratch, env, target)
        pnpm = shutil.which("pnpm.cmd" if os.name == "nt" else "pnpm")
        subprocess.run([pnpm, "build"], cwd=ROOT / "frontend", env=env, check=True)
        logs = HERE / "logs"
        logs.mkdir(exist_ok=True)
        with (logs / "api.log").open("w") as api_log, (logs / "frontend.log").open("w") as fl:
            children.append(
                subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "bc_app:create_test_app", "--factory",
                     "--host", "127.0.0.1", "--port", "18000", "--no-access-log"],
                    cwd=BACKEND, env=env, stdout=api_log, stderr=subprocess.STDOUT,
                )
            )  # fmt: skip
            children.append(
                subprocess.Popen(
                    [shutil.which("node"), "node_modules/next/dist/bin/next", "start",
                     "--hostname", "127.0.0.1", "--port", "13000"],
                    cwd=ROOT / "frontend", env=env, stdout=fl, stderr=subprocess.STDOUT,
                )
            )  # fmt: skip
            r.wait_ready("http://127.0.0.1:18000/readyz", children[0])
            r.wait_ready("http://127.0.0.1:13000/", children[1])
            STATE_OUT.write_text(
                json.dumps({"token": token, "run": target.run_id, "state": state})
            )
            print("STACK READY", flush=True)
            deadline = time.monotonic() + 3 * 3600
            while not STOP.exists() and time.monotonic() < deadline:
                for c in children:
                    if c.poll() is not None:
                        raise RuntimeError("An owned child exited")
                time.sleep(1)
            print("Stopping", flush=True)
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
        STATE_OUT.unlink(missing_ok=True)
        if state:
            subprocess.run(
                [bash, str(ROOT / "scripts/test-data-down.sh"), state],
                cwd=ROOT, env=env, check=True,
            )  # fmt: skip
            print("Generated D0 project removed", flush=True)
        if scratch is not None and target is not None:
            r.cleanup_journal_scratch(scratch, env, target)


if __name__ == "__main__":
    main()
