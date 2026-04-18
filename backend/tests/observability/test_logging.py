"""Unit tests for the `mask_query_string` structlog processor.

SECURITY.md §4.3 asserts the processor is active in the default chain.
Integration coverage (API key never appears in captured logs across
real request paths) lives in tests/security/test_no_secret_leak.py.
"""

from __future__ import annotations

import pytest

from hyperion.observability.logging import mask_query_string


def _run(event_dict: dict) -> dict:
    return mask_query_string(None, "info", dict(event_dict))


def test_masks_key_param() -> None:
    r = _run({"url": "https://api.steampowered.com/x?key=ABCDEF&foo=bar"})
    assert r["url"] == "https://api.steampowered.com/x?key=***&foo=bar"


def test_masks_api_key_param() -> None:
    r = _run({"url": "https://example.com/?api_key=verysecret"})
    assert "verysecret" not in r["url"]


def test_masks_password_and_token_and_sig() -> None:
    r = _run(
        {
            "pw_url": "https://x/?password=hunter2",
            "token_url": "https://x/?token=eyJabc",
            "sig_url": "https://x/?sig=signedvalue",
            "secret_url": "https://x/?secret=shhh",
        }
    )
    for k in ("pw_url", "token_url", "sig_url", "secret_url"):
        assert "=***" in r[k]


def test_case_insensitive() -> None:
    r = _run({"url": "https://x/?KEY=UPPERCASE"})
    assert "UPPERCASE" not in r["url"]


def test_preserves_non_sensitive_params() -> None:
    r = _run({"url": "https://x/?steamid=76561198000000000&format=json"})
    assert r["url"] == "https://x/?steamid=76561198000000000&format=json"


def test_multiple_sensitive_params_in_same_string() -> None:
    r = _run({"url": "https://x/?key=AAA&other=fine&token=BBB"})
    assert "AAA" not in r["url"]
    assert "BBB" not in r["url"]
    assert "other=fine" in r["url"]


def test_non_string_fields_untouched() -> None:
    r = _run({"count": 42, "steam_id": 76561198000000000, "flag": True})
    assert r == {"count": 42, "steam_id": 76561198000000000, "flag": True}


def test_string_without_query_param_untouched() -> None:
    r = _run({"message": "nothing sensitive here"})
    assert r["message"] == "nothing sensitive here"


def test_string_with_equals_but_no_sensitive_param() -> None:
    r = _run({"sql": "SELECT * FROM users WHERE steam_id = 76561198000000000"})
    assert "76561198000000000" in r["sql"]


def test_hyphenated_api_key_param() -> None:
    r = _run({"url": "https://x/?api-key=hunter2"})
    assert "hunter2" not in r["url"]
