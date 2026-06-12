"""Hostile-fixture tests for Steam OpenID verification.

SECURITY.md §4.1 and D3 hard requirement: ≥8 hostile fixtures covering
every documented attack vector. This file implements 8 hostile vectors
plus a 9th structural fixture that guards against future refactors
skipping the Steam `check_authentication` round-trip on the happy path.

Mapping (user's approved list → test function):
  (a) forged signature             → test_forged_signature_rejected
  (b) realm / return_to mismatch   → test_realm_or_return_to_mismatch
  (c) op_endpoint swap             → test_op_endpoint_swap_rejected
  (d) nonce replay                 → test_nonce_replay_rejected
  (e) nonce expiry                 → test_nonce_timestamp_outside_tolerance
  (f) claimed_id regex bypass      → test_claimed_id_regex_bypass_rejected
  (g) missing signed field         → test_missing_signed_field_rejected
  (h) tampered signed field        → test_tampered_signed_field_rejected
  +   structural / always-called   → test_check_authentication_always_called

Negative `check_authentication` path (Steam returns `is_valid:false`) is
exercised by (a) forged signature and (h) tampered signed field. Both
explicitly assert `stub.post_count == 1` so the Steam round-trip must
actually happen.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from hyperion.auth import nonce, steam
from hyperion.config import get_settings

_DEFAULT_STEAM_ID = 76561198000000000


class SteamStub:
    """Records POSTs to Steam's check_authentication endpoint and returns
    configurable is_valid responses."""

    def __init__(self, *, is_valid: bool) -> None:
        self.is_valid = is_valid
        self.post_count = 0
        self.last_request_data: dict[str, list[str]] = {}

    def _handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/openid/login") and request.method == "POST":
            self.post_count += 1
            if request.content:
                self.last_request_data = parse_qs(request.content.decode())
            body = "ns:http://specs.openid.net/auth/2.0\n"
            body += "is_valid:true\n" if self.is_valid else "is_valid:false\n"
            return httpx.Response(200, text=body)
        return httpx.Response(404, text="not found")

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handler)


def _now_response_nonce() -> str:
    """Build a response_nonce whose embedded ISO timestamp is 'now'."""
    prefix = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"{prefix}random-suffix-1234"


def _valid_payload(nonce_value: str, steam_id: int = _DEFAULT_STEAM_ID) -> dict[str, str]:
    """A callback payload that would pass every local check against the
    test-default Settings. Fixtures mutate one field to exercise one
    failure path each.
    """
    s = get_settings()
    return {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "id_res",
        "openid.op_endpoint": s.steam_openid_op_endpoint,
        "openid.realm": s.steam_openid_realm,
        "openid.return_to": f"{s.steam_openid_return_to}?nonce={nonce_value}",
        "openid.claimed_id": f"https://steamcommunity.com/openid/id/{steam_id}",
        "openid.identity": f"https://steamcommunity.com/openid/id/{steam_id}",
        "openid.response_nonce": _now_response_nonce(),
        "openid.assoc_handle": "1234567890",
        "openid.signed": (
            "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle"
        ),
        "openid.sig": "BASE64SIGNATURE==",
    }


# ---------------------------------------------------------------------------
# (a) Forged signature — Steam returns is_valid:false
# ---------------------------------------------------------------------------


async def test_forged_signature_rejected() -> None:
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    payload["openid.sig"] = "FORGEDSIGNATUREVALUE=="

    stub = SteamStub(is_valid=False)
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback):
            await steam.verify_callback(payload, issued.nonce, client)

    # Steam signature verification was exercised — round-trip happened.
    assert stub.post_count == 1


# ---------------------------------------------------------------------------
# (b) Realm / return_to mismatch — local rejection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        # openid.realm dropped: Steam (per OpenID 2.0 §11.4.2.1) doesn't echo
        # realm in the callback, so checking it against params was always
        # broken. return_to is the realm-binding defense (signed by Steam,
        # required to be within the realm by spec).
        ("openid.return_to", "http://evil.example/callback?nonce=REPLACEME"),
    ],
)
async def test_realm_or_return_to_mismatch(field: str, bad_value: str) -> None:
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    payload[field] = bad_value.replace("REPLACEME", issued.nonce)

    stub = SteamStub(is_valid=True)  # must not be called
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback):
            await steam.verify_callback(payload, issued.nonce, client)

    assert stub.post_count == 0, "local rejection must short-circuit before Steam"


# ---------------------------------------------------------------------------
# (c) op_endpoint swap — local rejection
# ---------------------------------------------------------------------------


async def test_op_endpoint_swap_rejected() -> None:
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    payload["openid.op_endpoint"] = "https://evil.example/openid/login"

    stub = SteamStub(is_valid=True)
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback):
            await steam.verify_callback(payload, issued.nonce, client)

    assert stub.post_count == 0


# ---------------------------------------------------------------------------
# (d) Nonce replay — second submission of a valid callback
# ---------------------------------------------------------------------------


async def test_nonce_replay_rejected() -> None:
    """Hostile: attacker captures a legitimate callback URL + cookie and
    submits it twice. First submission succeeds (emulated end-to-end
    here); second must fail at the consume step because the nonce has
    been deleted from Redis."""
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    stub = SteamStub(is_valid=True)

    async with httpx.AsyncClient(transport=stub.transport) as client:
        # First submission succeeds.
        steam_id = await steam.verify_callback(payload, issued.nonce, client)
        assert steam_id == _DEFAULT_STEAM_ID
        await nonce.consume(issued.nonce)

        # Second submission with the same cookie + URL — verify_callback
        # is still willing (Steam says is_valid:true again), but consume
        # MUST reject.
        replayed_steam_id = await steam.verify_callback(payload, issued.nonce, client)
        assert replayed_steam_id == _DEFAULT_STEAM_ID
        with pytest.raises(nonce.NonceAlreadyConsumed):
            await nonce.consume(issued.nonce)


# ---------------------------------------------------------------------------
# (e) Nonce timestamp outside tolerance — local rejection
# ---------------------------------------------------------------------------


async def test_nonce_timestamp_outside_tolerance() -> None:
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    old_ts = (datetime.now(UTC) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload["openid.response_nonce"] = f"{old_ts}stale-random-suffix"

    stub = SteamStub(is_valid=True)
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback, match="outside tolerance"):
            await steam.verify_callback(payload, issued.nonce, client)

    assert stub.post_count == 0


# ---------------------------------------------------------------------------
# (f) claimed_id regex bypass — local rejection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "claimed_id",
    [
        "https://steamcommunity.com/openid/id/../evil",
        "https://steamcommunity.com/openid/id/123abc",
        "https://attacker.example/steamcommunity.com/openid/id/76561198000000000",
        "https://steamcommunity.com/openid/id/",
        "http://steamcommunity.com/openid/id/76561198000000000",
    ],
)
async def test_claimed_id_regex_bypass_rejected(claimed_id: str) -> None:
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    payload["openid.claimed_id"] = claimed_id
    payload["openid.identity"] = claimed_id

    stub = SteamStub(is_valid=True)
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback):
            await steam.verify_callback(payload, issued.nonce, client)

    assert stub.post_count == 0


# ---------------------------------------------------------------------------
# (g) Missing signed field — openid.signed names a field not in payload
# ---------------------------------------------------------------------------


async def test_missing_signed_field_rejected() -> None:
    """openid.signed claims `identity` is signed, but the payload no
    longer has openid.identity. extract_signed_fields must reject."""
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    del payload["openid.identity"]

    stub = SteamStub(is_valid=True)
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback, match="signed field missing"):
            await steam.verify_callback(payload, issued.nonce, client)

    assert stub.post_count == 0


# ---------------------------------------------------------------------------
# (h) Tampered signed field — value changed after signing
# ---------------------------------------------------------------------------


async def test_tampered_signed_field_rejected() -> None:
    """A signed field's value was swapped after Steam signed it. Local
    checks still pass (structure is fine); Steam's check_authentication
    is where the signature mismatch is caught → is_valid:false."""
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)
    # Swap the claimed_id to a different, still-well-formed steam_id.
    tampered = "https://steamcommunity.com/openid/id/76561198999999999"
    payload["openid.claimed_id"] = tampered
    payload["openid.identity"] = tampered

    stub = SteamStub(is_valid=False)  # Steam rejects the tampered payload.
    async with httpx.AsyncClient(transport=stub.transport) as client:
        with pytest.raises(steam.InvalidOpenIdCallback):
            await steam.verify_callback(payload, issued.nonce, client)

    # Tamper detection is Steam's signature check — the round-trip MUST happen.
    assert stub.post_count == 1


# ---------------------------------------------------------------------------
# Structural — check_authentication is always called on a valid payload
# ---------------------------------------------------------------------------


async def test_check_authentication_always_called() -> None:
    """Structural guard (not a hostile fixture): verify_callback must
    always POST to Steam's check_authentication, regardless of whether
    local checks passed. Protects against a future refactor that silently
    skips the Steam call on happy path — which would make the module
    locally-verify-only, breaking the entire security model.

    Asserts (a) the POST happened, (b) the body carried
    openid.mode=check_authentication, (c) the returned steam_id matches.
    """
    issued = await nonce.issue()
    payload = _valid_payload(issued.nonce)

    stub = SteamStub(is_valid=True)
    async with httpx.AsyncClient(transport=stub.transport) as client:
        steam_id = await steam.verify_callback(payload, issued.nonce, client)

    assert steam_id == _DEFAULT_STEAM_ID
    assert stub.post_count == 1
    assert stub.last_request_data.get("openid.mode") == ["check_authentication"]
