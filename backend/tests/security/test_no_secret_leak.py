"""Integration-level secret-leak guard.

SECURITY.md §4.3: asserts the API key string and session secret never
appear in captured structlog output across both happy and failure
paths. Runs exercise the paths that most plausibly touch secrets:

 - Request middleware emits an access-log entry for a request whose
   URL query string contains `?key=<SENSITIVE>&steamid=...`. The
   `mask_query_string` processor must replace `key=...` before the
   JSON renderer produces the final string.
 - Auth logout emits `auth.logout` with steam_id + client — the
   session secret must not leak even in error paths.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import structlog
from httpx import ASGITransport, AsyncClient

from hyperion.config import get_settings
from hyperion.main import create_app
from hyperion.security.csrf import mint_token
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")

# Deliberately-distinctive sentinel values so a grep would find them
# unambiguously if they leaked.
_SENTINEL_API_KEY = "00000000000000000000000000000000"
_SENTINEL_SESSION_SECRET = "SESSION-SECRET-SENTINEL-NEVERLOGME"


@pytest.fixture
async def logged_app() -> AsyncIterator[AsyncClient]:
    """App + AsyncClient. `capture_logs` in the test body grabs everything
    structlog emits during the `with` block."""
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_access_log_masks_key_query_param(
    logged_app: AsyncClient,
) -> None:
    """The access-log middleware logs path (without query string) by
    design. Even so: any future addition that logs the full URL must
    route through mask_query_string, so the sentinel key never survives
    into captured output."""
    with structlog.testing.capture_logs() as cap:
        # Hit an endpoint with a `?key=<sentinel>` query — 401 is fine;
        # the point is the request path traverses the middleware.
        await logged_app.get(f"/me?key={_SENTINEL_API_KEY}&steamid=76561198000000000")

    dumped = str(cap)
    assert _SENTINEL_API_KEY not in dumped, (
        f"API key sentinel leaked into captured logs: {dumped!r}"
    )


async def test_login_success_log_does_not_contain_session_secret(
    logged_app: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Log a successful logout (via session.create + /auth/logout). The
    session secret is in-process state — it must never be a log field
    value, and structlog's default serialization of SecretStr must stay
    masked."""
    # Force a known sentinel value into the in-memory Settings secret.
    # We do this via env + Settings.cache_clear() so the next get_settings()
    # re-reads.
    monkeypatch.setenv("SESSION_SECRET", _SENTINEL_SESSION_SECRET)
    from hyperion.config import get_settings as _get

    _get.cache_clear()

    settings = get_settings()
    attrs = await issue_session(steam_id=76561198000000042)
    logged_app.cookies.set(settings.session_cookie_name, attrs["value"])
    token = mint_token(attrs["value"])

    with structlog.testing.capture_logs() as cap:
        r = await logged_app.post("/auth/logout", headers={"X-CSRF-Token": token})
    assert r.status_code == 204

    dumped = str(cap)
    assert _SENTINEL_SESSION_SECRET not in dumped, (
        f"Session secret sentinel leaked into captured logs: {dumped!r}"
    )

    # Restore cached settings to the test-wide default so later tests
    # don't see the sentinel value.
    _get.cache_clear()


async def test_failed_auth_callback_logs_reason_not_secret(
    logged_app: AsyncClient,
) -> None:
    """An error path through /auth/steam/callback emits
    auth.login.failure with a `reason` field. The reason string must be
    a short identifier like `missing_nonce_cookie`, never a payload
    excerpt."""
    with structlog.testing.capture_logs() as cap:
        r = await logged_app.get("/auth/steam/callback")  # no nonce cookie
    # Redirect on failure.
    assert r.status_code in (302, 307)

    failure_events = [e for e in cap if e.get("event") == "auth.login.failure"]
    assert failure_events, "expected an auth.login.failure event"
    # Reason is a stable identifier — never more than 40 chars.
    for event in failure_events:
        assert "reason" in event
        assert isinstance(event["reason"], str)
        assert len(event["reason"]) <= 40
