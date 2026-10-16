"""Guarded synthetic provider and response barriers. Never imported by production."""

from __future__ import annotations

import asyncio
import hmac
import html
import json
import os
import secrets
import subprocess
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import TypeAdapter
from sqlalchemy import select

from tests.db_guard import TestDatabase, parse_test_database, verify_compose_target

ACCOUNTS = {"A": 76561198000001001, "B": 76561198000001002}
API = "http://127.0.0.1:18000"
FRONTEND = "http://127.0.0.1:13000"


def verify_provider(
    request: httpx.Request, issued: dict[str, dict[str, str]], endpoint: str
) -> httpx.Response:
    """Mock only Steam's outbound signature roundtrip; reject every other call."""
    pairs = parse_qsl(request.content.decode())
    params = dict(pairs)
    assertion = issued.get(params.get("openid.sig", ""))
    expected = dict(assertion or {}, **{"openid.mode": "check_authentication"})
    if assertion is not None:
        expected.update(dict(parse_qsl(urlparse(assertion["openid.return_to"]).query)))
    if (
        request.method != "POST"
        or str(request.url) != endpoint
        or assertion is None
        or len(pairs) != len(params)
        or params != expected
    ):
        raise RuntimeError("Unmatched outbound provider request denied")
    return httpx.Response(200, text="ns:http://specs.openid.net/auth/2.0\nis_valid:true\n")


def confirm_redis_target(target: TestDatabase, port: int, metadata: dict) -> None:
    """Consume the same D0 run identity for Redis before application connections."""
    labels = metadata.get("Config", {}).get("Labels", {})
    ports = metadata.get("NetworkSettings", {}).get("Ports", {})
    if (
        labels.get("com.docker.compose.project") != target.project
        or labels.get("com.docker.compose.service") != "redis"
        or labels.get("io.hyperion.test.run") != target.run_id
        or labels.get("io.hyperion.test.sentinel") != "disposable"
        or ports.get("6379/tcp") != [{"HostIp": "127.0.0.1", "HostPort": str(port)}]
    ):
        raise RuntimeError("Docker Redis project/run/sentinel/port identity mismatch")


def verify_redis_target(target: TestDatabase, port: int) -> None:
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            f"label=com.docker.compose.project={target.project}",
            "--filter",
            "label=com.docker.compose.service=redis",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    containers = result.stdout.split()
    if len(containers) != 1:
        raise RuntimeError("Exactly one dedicated test Redis container required")
    result = subprocess.run(
        ["docker", "inspect", containers[0]],
        check=True,
        capture_output=True,
        text=True,
    )
    confirm_redis_target(target, port, json.loads(result.stdout)[0])


class ResponseBarrier:
    def __init__(self):
        self.path: str | None = None
        self.held = asyncio.Event()
        self.release = asyncio.Event()

    def arm(self, path: str):
        if self.path or (self.held.is_set() and not self.release.is_set()):
            raise HTTPException(409, "A response barrier is already active")
        self.path = path
        self.held.clear()
        self.release.clear()


class BarrierMiddleware:
    """Hold actual ASGI headers, including Set-Cookie, after domain execution."""

    def __init__(self, app, barrier: ResponseBarrier):
        self.app, self.barrier = app, barrier

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        selected = self.barrier.path == scope["path"]
        if selected:
            self.barrier.path = None

        async def gated(message):
            if selected and message["type"] == "http.response.start":
                self.barrier.held.set()
                await asyncio.wait_for(self.barrier.release.wait(), timeout=45)
            await send(message)

        await self.app(scope, receive, gated)


def create_test_app():
    # This must remain before application imports/settings or connection creation.
    target = parse_test_database(os.environ)
    verify_compose_target(target)
    token = os.environ.get("HYPERION_E2E_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("Explicit isolated test control token required")
    if os.environ.get("DATABASE_URL") != target.url:
        raise RuntimeError("Application and isolated test database must match")
    if os.environ.get("REDIS_URL") != os.environ.get("TEST_REDIS_URL"):
        raise RuntimeError("Application and isolated test Redis must match")
    redis_url = urlparse(os.environ.get("TEST_REDIS_URL", ""))
    if (
        redis_url.scheme != "redis"
        or redis_url.hostname != "127.0.0.1"
        or not redis_url.port
        or not 1024 <= redis_url.port <= 65535
        or redis_url.port == 6379
        or not redis_url.password
        or redis_url.path != "/0"
        or redis_url.query
        or redis_url.fragment
        or redis_url.username not in (None, "")
    ):
        raise RuntimeError("Refusing non-isolated test Redis")
    verify_redis_target(target, redis_url.port)
    from tests.e2e_runner import validate_journal_scratch

    validate_journal_scratch(os.environ, target)
    backend = Path(__file__).resolve().parents[1]
    if any((directory / ".env").exists() for directory in (backend, backend.parent)):
        raise RuntimeError("Refusing dotenv-bearing isolated test checkout")

    from hyperion.config import get_settings

    get_settings.cache_clear()
    # Explicitly disable dotenv loading; all settings come from the clean runner env.
    from hyperion.config import Settings

    settings = Settings(_env_file=None)
    if (
        settings.frontend_url != FRONTEND
        or settings.steam_openid_return_to != f"{API}/auth/steam/callback"
        or settings.steam_openid_realm != API
        or settings.steam_openid_op_endpoint != f"{API}/__test/provider"
        or settings.session_cookie_secure
        or settings.steam_api_key.get_secret_value()
    ):
        raise RuntimeError("Refusing non-loopback or credentialed test configuration")
    # No dotenv file exists and all application settings originate in the clean runner env.
    get_settings()

    from hyperion.auth.models import User
    from hyperion.db import get_engine, get_sessionmaker
    from hyperion.main import create_app
    from hyperion.preferences.service import get_preferences
    from hyperion.redis_client import get_redis
    from tests.db_fixtures import check_database
    from tests.e2e_workflows import CsrfFaultMiddleware, WorkflowState

    workflow = WorkflowState()
    issued: dict[str, dict[str, str]] = {}
    barrier = ResponseBarrier()
    waits = {name: ResponseBarrier() for name in ("run", "me", "state")}

    app = create_app()
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):
        # Connected identity is checked before any fixture/provider route becomes live.
        async with get_engine().connect() as connection:
            await check_database(connection, target)
        async with original_lifespan(application):
            await application.state.http_client.aclose()
            application.state.http_client = httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: verify_provider(
                        request, issued, settings.steam_openid_op_endpoint
                    )
                )
            )
            await workflow.start()
            try:
                yield
            finally:
                await workflow.close()
                barrier.release.set()
                for waiter in waits.values():
                    waiter.release.set()

    app.router.lifespan_context = lifespan
    app.add_middleware(BarrierMiddleware, barrier=barrier)
    app.add_middleware(CsrfFaultMiddleware, workflow=workflow)
    for waiter in waits.values():
        app.add_middleware(BarrierMiddleware, barrier=waiter)

    def control(request: Request):
        if not hmac.compare_digest(request.headers.get("X-Test-Run-Token", ""), token):
            raise HTTPException(403, "Test control denied")

    workflow.install_routes(app, control, target)

    @app.get("/__test/provider", response_class=HTMLResponse)
    async def provider(request: Request):
        params = dict(request.query_params)
        return_to = params.get("openid.return_to", "")
        if not return_to.startswith(f"{API}/auth/steam/callback?nonce="):
            raise HTTPException(400, "Invalid synthetic provider request")
        case = params.get("case")
        if case is None:
            links = "".join(
                f'<p><a href="{html.escape("?" + urlencode(dict(params, case=key)))}">'
                f"Synthetic {key}</a></p>"
                for key in ACCOUNTS
            )
            return HTMLResponse(f"<h1>Mock Steam provider — synthetic accounts only</h1>{links}")
        if case not in ACCOUNTS:
            raise HTTPException(400, "Unknown synthetic account")
        claimed = f"https://steamcommunity.com/openid/id/{ACCOUNTS[case]}"
        assertion = {
            "openid.ns": "http://specs.openid.net/auth/2.0",
            "openid.mode": "id_res",
            "openid.claimed_id": claimed,
            "openid.identity": claimed,
            "openid.return_to": return_to,
            "openid.op_endpoint": settings.steam_openid_op_endpoint,
            "openid.response_nonce": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            + secrets.token_hex(8),
            "openid.signed": "claimed_id,identity,return_to,response_nonce,op_endpoint",
            "openid.sig": secrets.token_urlsafe(32),
        }
        issued[assertion["openid.sig"]] = assertion
        return RedirectResponse(return_to + "&" + urlencode(assertion), status_code=302)

    @app.post("/__test/barrier/{action}")
    async def barrier_control(action: str, request: Request):
        control(request)
        if action == "logout":
            barrier.arm("/auth/logout")
        elif action == "preferences":
            barrier.arm("/preferences")
        elif action == "release":
            barrier.release.set()
        elif action != "status":
            raise HTTPException(404)
        return {"held": barrier.held.is_set(), "released": barrier.release.is_set()}

    @app.post("/__test/wait/{name}/{action}")
    async def wait_control(name: str, action: str, request: Request):
        control(request)
        if name not in waits:
            raise HTTPException(404)
        waiter = waits[name]
        if action == "arm":
            paths = {"run": "/recommend/runs", "me": "/me"}
            if name == "state":
                app_id = (await request.json()).get("app_id")
                if (
                    isinstance(app_id, bool)
                    or not isinstance(app_id, int)
                    or app_id not in range(10001, 10151)
                ):
                    raise HTTPException(400, "Synthetic catalog app required")
                paths[name] = f"/library/games/{app_id}/state"
            waiter.arm(paths[name])
        elif action == "release":
            waiter.release.set()
        elif action != "status":
            raise HTTPException(404)
        return {"held": waiter.held.is_set(), "released": waiter.release.is_set()}

    @app.get("/__test/evidence")
    async def evidence(request: Request):
        control(request)
        result = {}
        async with get_sessionmaker()() as db:
            for label, steam_id in ACCOUNTS.items():
                generation = await db.scalar(
                    select(User.auth_generation).where(User.steam_id == steam_id)
                )
                if generation is not None:
                    prefs = await get_preferences(db, steam_id, expected_auth_generation=generation)
                    result[label] = TypeAdapter(type(prefs)).dump_python(prefs, mode="json")
        counts = dict.fromkeys(ACCOUNTS, 0)
        async for key in get_redis().scan_iter(match="session:*"):
            raw = await get_redis().get(key)
            if raw:
                identity = json.loads(raw)["steam_id"]
                for label, steam_id in ACCOUNTS.items():
                    if identity == steam_id:
                        counts[label] += 1
        return {"preferences": result, "session_counts": counts, **await workflow.evidence()}

    return app
