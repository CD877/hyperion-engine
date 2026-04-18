"""Unit tests for pure helpers in `hyperion.auth.steam`.

Hostile end-to-end fixtures for `verify_callback` live in
`test_openid_hostile.py`. This file tests the individual building blocks.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hyperion.auth.steam import (
    CLAIMED_ID_RE,
    InvalidOpenIdCallback,
    build_login_url,
    check_response_nonce_timestamp,
    extract_signed_fields,
    parse_claimed_id,
)
from hyperion.config import get_settings

# --- parse_claimed_id -----------------------------------------------------


def test_parse_claimed_id_accepts_valid() -> None:
    claimed_id = "https://steamcommunity.com/openid/id/76561198000000000"
    assert parse_claimed_id(claimed_id) == 76561198000000000


def test_parse_claimed_id_rejects_wrong_host() -> None:
    with pytest.raises(InvalidOpenIdCallback):
        parse_claimed_id("https://attacker.example/steamcommunity.com/openid/id/76561198000000000")


def test_parse_claimed_id_rejects_path_traversal() -> None:
    with pytest.raises(InvalidOpenIdCallback):
        parse_claimed_id("https://steamcommunity.com/openid/id/../evil")


def test_parse_claimed_id_rejects_non_numeric_suffix() -> None:
    with pytest.raises(InvalidOpenIdCallback):
        parse_claimed_id("https://steamcommunity.com/openid/id/123abc")


def test_parse_claimed_id_rejects_empty_suffix() -> None:
    with pytest.raises(InvalidOpenIdCallback):
        parse_claimed_id("https://steamcommunity.com/openid/id/")


def test_parse_claimed_id_rejects_http_scheme() -> None:
    with pytest.raises(InvalidOpenIdCallback):
        parse_claimed_id("http://steamcommunity.com/openid/id/76561198000000000")


def test_parse_claimed_id_rejects_trailing_junk() -> None:
    with pytest.raises(InvalidOpenIdCallback):
        parse_claimed_id("https://steamcommunity.com/openid/id/76561198000000000#extra")


def test_regex_anchored_at_both_ends() -> None:
    # Regression: regex must use ^...$ anchors, not `match` alone on unanchored pattern.
    assert CLAIMED_ID_RE.pattern.startswith("^")
    assert CLAIMED_ID_RE.pattern.endswith("$")


# --- extract_signed_fields ------------------------------------------------


def _base_signed_payload() -> dict[str, str]:
    """Minimal valid payload with all required fields signed."""
    signed = "claimed_id,identity,return_to,response_nonce,op_endpoint,assoc_handle,sig,mode"
    return {
        "openid.signed": signed,
        "openid.claimed_id": "https://steamcommunity.com/openid/id/76561198000000000",
        "openid.identity": "https://steamcommunity.com/openid/id/76561198000000000",
        "openid.return_to": "http://localhost:8000/auth/steam/callback?nonce=abc",
        "openid.response_nonce": "2026-04-18T14:30:00Zrandompart",
        "openid.op_endpoint": "https://steamcommunity.com/openid/login",
        "openid.assoc_handle": "1234567890",
        "openid.sig": "signaturevalue",
        "openid.mode": "id_res",
    }


def test_extract_signed_fields_returns_signed_only() -> None:
    payload = _base_signed_payload()
    # Inject an UNSIGNED field — it must not appear in the result.
    payload["openid.unsigned_field"] = "evil"
    result = extract_signed_fields(payload)
    assert "unsigned_field" not in result
    assert result["claimed_id"] == payload["openid.claimed_id"]


def test_extract_signed_fields_rejects_missing_openid_signed() -> None:
    payload = _base_signed_payload()
    del payload["openid.signed"]
    with pytest.raises(InvalidOpenIdCallback, match="missing openid.signed"):
        extract_signed_fields(payload)


def test_extract_signed_fields_rejects_signed_field_absent_from_payload() -> None:
    payload = _base_signed_payload()
    # Pretend claimed_id is signed but don't provide it.
    del payload["openid.claimed_id"]
    with pytest.raises(InvalidOpenIdCallback, match="signed field missing"):
        extract_signed_fields(payload)


def test_extract_signed_fields_rejects_required_field_not_in_signed_list() -> None:
    payload = _base_signed_payload()
    # Remove claimed_id from the signed list — it's a REQUIRED signed field.
    payload["openid.signed"] = "identity,return_to,response_nonce,op_endpoint,assoc_handle,sig,mode"
    with pytest.raises(InvalidOpenIdCallback, match="required field not signed"):
        extract_signed_fields(payload)


# --- check_response_nonce_timestamp --------------------------------------


def test_timestamp_accepts_within_tolerance() -> None:
    now = datetime(2026, 4, 18, 14, 30, 0, tzinfo=UTC)
    nonce = "2026-04-18T14:28:00Zrandom"
    check_response_nonce_timestamp(nonce, now=now)  # 2 min past — fine


def test_timestamp_rejects_too_old() -> None:
    now = datetime(2026, 4, 18, 14, 30, 0, tzinfo=UTC)
    nonce = "2026-04-18T14:20:00Zrandom"  # 10 min past
    with pytest.raises(InvalidOpenIdCallback, match="outside tolerance"):
        check_response_nonce_timestamp(nonce, now=now)


def test_timestamp_rejects_too_future() -> None:
    now = datetime(2026, 4, 18, 14, 30, 0, tzinfo=UTC)
    nonce = "2026-04-18T14:40:00Zrandom"  # 10 min future
    with pytest.raises(InvalidOpenIdCallback, match="outside tolerance"):
        check_response_nonce_timestamp(nonce, now=now)


def test_timestamp_rejects_malformed() -> None:
    now = datetime(2026, 4, 18, 14, 30, 0, tzinfo=UTC)
    with pytest.raises(InvalidOpenIdCallback, match="malformed"):
        check_response_nonce_timestamp("not-a-timestamp-at-all", now=now)


def test_timestamp_rejects_too_short() -> None:
    now = datetime(2026, 4, 18, 14, 30, 0, tzinfo=UTC)
    with pytest.raises(InvalidOpenIdCallback, match="too short"):
        check_response_nonce_timestamp("short", now=now)


# --- build_login_url ------------------------------------------------------


def test_build_login_url_uses_op_endpoint_from_settings() -> None:
    url = build_login_url(
        realm="http://localhost:8000",
        return_to="http://localhost:8000/auth/steam/callback?nonce=xyz",
    )
    settings = get_settings()
    assert url.startswith(settings.steam_openid_op_endpoint + "?")
    expected_rt = (
        "openid.return_to=http%3A%2F%2Flocalhost%3A8000%2Fauth%2Fsteam%2Fcallback%3Fnonce%3Dxyz"
    )
    assert expected_rt in url
    assert "openid.mode=checkid_setup" in url
    assert "openid.ns=http%3A%2F%2Fspecs.openid.net%2Fauth%2F2.0" in url
