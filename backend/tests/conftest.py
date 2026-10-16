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


@pytest.fixture(scope="session", autouse=True)
def private_erasure_journals(tmp_path_factory):
    from hyperion.config import get_settings
    from hyperion.privacy.journal import Journal

    root = tmp_path_factory.mktemp("erasure-journal")
    journal = Journal(root / "primary" / "intents.jsonl", root / "copy" / "intents.jsonl")
    journal.initialize()
    old = {
        key: os.environ.get(key) for key in ("ERASURE_JOURNAL_PATH", "ERASURE_JOURNAL_COPY_PATH")
    }
    os.environ["ERASURE_JOURNAL_PATH"] = str(journal.primary)
    os.environ["ERASURE_JOURNAL_COPY_PATH"] = str(journal.copy)
    get_settings.cache_clear()
    yield journal
    for key, value in old.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    get_settings.cache_clear()


from tests.auth_helpers import account_generations, account_sessions  # noqa: F401,E402
