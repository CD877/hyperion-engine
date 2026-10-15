"""Test-suite wide fixtures and env setup.

Required secrets (`SESSION_SECRET`, `NONCE_SECRET`) are seeded here at
module load — before any test module imports `hyperion.config` — so
Settings() instantiation succeeds without a real `.env` on disk.
Uses `setdefault` so real env values (e.g. in CI with test secrets)
win over these synthetic ones.
"""

import os
import secrets as _secrets

os.environ.setdefault("SESSION_SECRET", _secrets.token_urlsafe(48))
os.environ.setdefault("NONCE_SECRET", _secrets.token_urlsafe(48))
os.environ.setdefault("CSRF_SECRET", _secrets.token_urlsafe(48))

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from hyperion.main import create_app  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


pytest_plugins = ("tests.db_fixtures",)

from tests.auth_helpers import account_generations, account_sessions  # noqa: F401,E402
