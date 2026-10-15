"""Unit tests for the narrator module.

The Anthropic SDK is mocked — these tests verify the prompt-building,
caching layout, and error handling, not the LLM itself. Real-API smoke
testing happens in the dev environment when ANTHROPIC_API_KEY is set.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import anthropic
import pytest
from pydantic import SecretStr

from hyperion.config import Settings, get_settings
from hyperion.narrator.caller import (
    NarrateInput,
    NarratorError,
    NarratorUnavailableError,
    narrate,
    reset_client,
)
from hyperion.profile.models import PlayerProfile


def _profile() -> PlayerProfile:
    """Minimal-but-realistic profile fixture."""
    p = PlayerProfile(
        steam_id=76561198000000000,
        computed_at=datetime(2026, 5, 12, tzinfo=UTC),
        taste_embedding=[0.1] * 16,
        recent_taste_embedding=[],
        games_owned=121,
        total_playtime_minutes=322610,
        completionist=0.293,
        avg_session_hours=0.75,
        stickiness=0.711,
        recency_drift=0.05,
        difficulty_seeker=0.607,
        genre_fingerprint={"Strategy": 0.3, "Fighting": 0.15, "4X": 0.1},
        session_profile="short",
        recent_session_profile="",
        inferred_total_sessions=352,
        inferred_median_session_hours=0.5,
        inferred_p90_session_hours=3.0,
        binge_coefficient=0.983,
        achievement_velocity=1.88,
        weekday_distribution=[0.143] * 7,
        hour_distribution=[1 / 24] * 24,
        dominant_curve_shape="steady",
    )
    return p


def _payload() -> NarrateInput:
    return NarrateInput(
        mode="playstyle",
        game_name="Mortal Kombat 1",
        score=0.96,
        reasons=["Matches your Fighting preference", "Fits your 3.0h-binge rhythm"],
        explanation={
            "mode": "playstyle",
            "base_score": 0.72,
            "final_score": 0.96,
            "contributions": [
                {
                    "name": "tag_overlap",
                    "fit": 0.85,
                    "weight": 0.24,
                    "label": "Matches your Fighting preference",
                },
                {
                    "name": "session_fit",
                    "fit": 0.78,
                    "weight": 0.2,
                    "label": "Fits your 3.0h-binge rhythm",
                },
            ],
            "adjustments": [],
            "neighbours": [],
        },
    )


@pytest.fixture(autouse=True)
def reset_module_state():
    """Each test starts with a fresh client cache."""
    reset_client()
    # Clear cached settings — let each test set its own ANTHROPIC_API_KEY.
    get_settings.cache_clear()
    yield
    reset_client()
    get_settings.cache_clear()


@pytest.fixture
def with_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure ANTHROPIC_API_KEY is set so the client constructs."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    # Other required secrets — Settings validators reject empty values.
    monkeypatch.setenv("SESSION_SECRET", "x" * 32)
    monkeypatch.setenv("NONCE_SECRET", "x" * 32)
    monkeypatch.setenv("CSRF_SECRET", "x" * 32)


class TestNarratorUnavailable:
    @pytest.mark.asyncio
    async def test_raises_when_api_key_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "")
        monkeypatch.setenv("SESSION_SECRET", "x" * 32)
        monkeypatch.setenv("NONCE_SECRET", "x" * 32)
        monkeypatch.setenv("CSRF_SECRET", "x" * 32)
        with pytest.raises(NarratorUnavailableError):
            await narrate(_profile(), _payload())


class TestNarratePromptShape:
    @pytest.mark.asyncio
    async def test_calls_anthropic_with_expected_shape(
        self, with_api_key: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Capture the params passed to messages.create.
        captured: dict = {}

        async def fake_create(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="A solid pick.")],
                usage=SimpleNamespace(
                    input_tokens=10,
                    output_tokens=5,
                    cache_creation_input_tokens=0,
                    cache_read_input_tokens=0,
                ),
                stop_reason="end_turn",
            )

        fake_client = MagicMock()
        fake_client.messages.create = AsyncMock(side_effect=fake_create)
        monkeypatch.setattr("hyperion.narrator.caller._client", fake_client)

        prose = await narrate(_profile(), _payload())
        assert prose == "A solid pick."

        # Expected model + low effort + no thinking.
        assert captured["model"] == "claude-opus-4-7"
        assert captured["output_config"] == {"effort": "low"}
        assert "thinking" not in captured

        # System is a list with cache_control on the LAST block.
        system = captured["system"]
        assert isinstance(system, list) and len(system) >= 2
        assert system[-1].get("cache_control") == {"type": "ephemeral"}
        # Persona / first block must NOT carry cache_control — the marker
        # only goes on the last block of the cacheable prefix.
        assert system[0].get("cache_control") is None

        # Profile JSON should be sorted-key serialised — guards against the
        # silent invalidator failure mode (dict iter order varies, cache misses).
        profile_block_text = system[1]["text"]
        assert "Player profile:" in profile_block_text
        # Extract JSON and verify keys are sorted alphabetically.
        json_part = profile_block_text.split("Player profile:\n", 1)[1]
        parsed = json.loads(json_part)
        assert list(parsed.keys()) == sorted(parsed.keys())

        # User message carries the per-pick payload.
        user_content = captured["messages"][0]["content"]
        assert "Mortal Kombat 1" in user_content
        assert "Fighting" in user_content

    @pytest.mark.asyncio
    async def test_stitches_multiple_text_blocks(
        self, with_api_key: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Anthropic occasionally splits long output across multiple text
        # blocks. We should join them on whitespace.
        fake_client = MagicMock()
        fake_client.messages.create = AsyncMock(
            return_value=SimpleNamespace(
                content=[
                    SimpleNamespace(type="text", text="First sentence."),
                    SimpleNamespace(type="text", text="Second sentence."),
                ],
                usage=SimpleNamespace(
                    input_tokens=10,
                    output_tokens=5,
                    cache_creation_input_tokens=0,
                    cache_read_input_tokens=0,
                ),
                stop_reason="end_turn",
            )
        )
        monkeypatch.setattr("hyperion.narrator.caller._client", fake_client)

        prose = await narrate(_profile(), _payload())
        assert prose == "First sentence. Second sentence."

    @pytest.mark.asyncio
    async def test_raises_on_empty_response(
        self, with_api_key: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake_client = MagicMock()
        fake_client.messages.create = AsyncMock(
            return_value=SimpleNamespace(
                content=[],
                usage=SimpleNamespace(
                    input_tokens=10,
                    output_tokens=0,
                    cache_creation_input_tokens=0,
                    cache_read_input_tokens=0,
                ),
                stop_reason="end_turn",
            )
        )
        monkeypatch.setattr("hyperion.narrator.caller._client", fake_client)

        with pytest.raises(NarratorError, match="empty"):
            await narrate(_profile(), _payload())


class TestNarratorErrorMapping:
    @pytest.mark.asyncio
    async def test_anthropic_api_error_becomes_narrator_error(
        self, with_api_key: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake_client = MagicMock()

        async def boom(**kwargs):
            # Construct an APIError using the abstract base — APIStatusError needs
            # message+response+body. APIError(message, request, body) is the simplest
            # public path.
            request = MagicMock()
            raise anthropic.APIError("rate limited", request=request, body=None)

        fake_client.messages.create = AsyncMock(side_effect=boom)
        monkeypatch.setattr("hyperion.narrator.caller._client", fake_client)

        with pytest.raises(NarratorError, match="Anthropic API error"):
            await narrate(_profile(), _payload())


class TestSettingsLoad:
    def test_anthropic_key_defaults_to_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        # Inject the other required secrets so the Settings constructor doesn't
        # 422 — we only care about the anthropic field default here.
        monkeypatch.setenv("SESSION_SECRET", "x" * 32)
        monkeypatch.setenv("NONCE_SECRET", "x" * 32)
        monkeypatch.setenv("CSRF_SECRET", "x" * 32)
        s = Settings()
        assert isinstance(s.anthropic_api_key, SecretStr)
        assert s.anthropic_api_key.get_secret_value() == ""
