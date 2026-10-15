"""Pure regression for the existing profile CLI's JSON transport boundary."""

import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import MappingProxyType
from unittest.mock import AsyncMock

import pytest

from hyperion import db
from hyperion.profile import __main__ as cli
from hyperion.profile import builder
from hyperion.profile.models import PlayerProfile


@pytest.mark.parametrize("fingerprint", [{}, {"RPG": 0.7, "Action": 0.3}])
async def test_compute_prints_json_without_mutating_immutable_profile(
    fingerprint,
    monkeypatch,
    capsys,
):
    now = datetime(2026, 10, 15, tzinfo=UTC)
    profile = PlayerProfile(1, now, genre_fingerprint=fingerprint)
    assert isinstance(profile.genre_fingerprint, MappingProxyType)
    session = object()

    @asynccontextmanager
    async def session_scope():
        yield session

    build = AsyncMock(return_value=profile)
    dispose = AsyncMock()
    monkeypatch.setattr(db, "get_sessionmaker", lambda: session_scope)
    monkeypatch.setattr(db, "dispose_engine", dispose)
    monkeypatch.setattr(builder, "build_profile", build)

    await cli._run_compute(1)

    output = json.loads(capsys.readouterr().out)
    assert output == {
        "steam_id": 1,
        "computed_at": now.isoformat(),
        "completionist": 0.0,
        "avg_session_hours": 0.0,
        "stickiness": 0.0,
        "recency_drift": 0.0,
        "difficulty_seeker": 0.0,
        "genre_fingerprint": fingerprint,
        "session_profile": "unknown",
        "taste_embedding_dims": 0,
    }
    assert dict(profile.genre_fingerprint) == fingerprint
    with pytest.raises(TypeError):
        profile.genre_fingerprint["mutated"] = 1.0
    build.assert_awaited_once_with(session, 1)
    dispose.assert_awaited_once_with()
