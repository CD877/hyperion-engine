"""Steam OpenID 2.0 verification, hand-rolled.

SECURITY.md §4.1 cites this module by name and symbol. Local checks
(realm, return_to, op_endpoint, response_nonce timestamp, claimed_id
regex, signed-field presence) happen here. Signature verification is
delegated to Steam via the `openid.mode=check_authentication` POST —
Steam is the signature authority, we are not. Do not introduce local
HMAC verification.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import httpx

from hyperion.config import get_settings

CLAIMED_ID_RE = re.compile(r"^https://steamcommunity\.com/openid/id/(\d{17,20})$")

# Fields that MUST appear in `openid.signed`. If any of these isn't signed,
# the attacker has left load-bearing data outside the signature. Reject.
REQUIRED_SIGNED_FIELDS: tuple[str, ...] = (
    "claimed_id",
    "identity",
    "return_to",
    "response_nonce",
    "op_endpoint",
)

# ISO-8601 prefix in response_nonce: "YYYY-MM-DDTHH:MM:SSZ".
_RESPONSE_NONCE_ISO_LEN = 20

# Server-clock tolerance for response_nonce timestamps.
_RESPONSE_NONCE_TOLERANCE = timedelta(minutes=5)

# Steam's check_authentication response body is plain key:value lines.
# We want `is_valid:true` as a whole, trimmed line — never a substring match
# (substring would be fooled by e.g. `is_valid:true_attacker`).
_IS_VALID_TRUE_LINE = "is_valid:true"


class InvalidOpenIdCallback(Exception):
    """Any failure in the OpenID callback pipeline. Route handlers catch this
    and redirect to `/?error=auth_failed` — no internal detail leaks."""


def build_login_url(realm: str, return_to: str) -> str:
    """Build the URL to redirect the user to Steam's OpenID endpoint.

    `return_to` must already carry the login nonce as a query param; the
    route handler adds it before this call.
    """
    settings = get_settings()
    params = {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to,
        "openid.realm": realm,
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
    }
    return f"{settings.steam_openid_op_endpoint}?{urllib.parse.urlencode(params)}"


def parse_claimed_id(claimed_id: str) -> int:
    """Extract the steam_id via strict regex.

    Accepts ONLY `https://steamcommunity.com/openid/id/<17-20 digits>`.
    Never a substring match; rejects path-traversal, wrong-host, and
    trailing-junk attempts that a sloppy substring check would allow.
    """
    m = CLAIMED_ID_RE.match(claimed_id)
    if not m:
        raise InvalidOpenIdCallback("malformed claimed_id")
    steam_id = int(m.group(1))
    if steam_id < 1 or steam_id >= 2**63:
        raise InvalidOpenIdCallback("steam_id out of range")
    return steam_id


def extract_signed_fields(params: Mapping[str, str]) -> dict[str, str]:
    """Return only the fields enumerated in `openid.signed`.

    Raises if any name in `openid.signed` has no corresponding
    `openid.<name>` value in the payload (the "sign a field that isn't
    there" attack), or if any of REQUIRED_SIGNED_FIELDS is absent from
    the signed list.
    """
    signed = params.get("openid.signed", "")
    if not signed:
        raise InvalidOpenIdCallback("missing openid.signed")

    fields = [f.strip() for f in signed.split(",") if f.strip()]
    signed_set = set(fields)

    for required in REQUIRED_SIGNED_FIELDS:
        if required not in signed_set:
            raise InvalidOpenIdCallback(f"required field not signed: {required}")

    result: dict[str, str] = {}
    for field in fields:
        key = f"openid.{field}"
        if key not in params:
            raise InvalidOpenIdCallback(f"signed field missing from payload: {field}")
        result[field] = params[key]

    return result


def check_response_nonce_timestamp(
    response_nonce: str,
    now: datetime | None = None,
) -> None:
    """Reject if `openid.response_nonce`'s embedded timestamp is outside
    ±5 minutes of the server clock. `response_nonce` format is
    `YYYY-MM-DDTHH:MM:SSZ<random>`.
    """
    if len(response_nonce) < _RESPONSE_NONCE_ISO_LEN:
        raise InvalidOpenIdCallback("response_nonce too short")
    ts_str = response_nonce[:_RESPONSE_NONCE_ISO_LEN]
    try:
        ts = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as e:
        raise InvalidOpenIdCallback("malformed response_nonce timestamp") from e
    current = now or datetime.now(UTC)
    if abs(current - ts) > _RESPONSE_NONCE_TOLERANCE:
        raise InvalidOpenIdCallback("response_nonce timestamp outside tolerance")


async def verify_callback(
    params: Mapping[str, str],
    expected_nonce: str,
    http_client: httpx.AsyncClient,
) -> int:
    """Verify a Steam OpenID callback end-to-end. Returns the steam_id on
    success; raises `InvalidOpenIdCallback` on any failure.

    Local checks run first so cheap rejections short-circuit and never
    touch the network. The final `check_authentication` POST is the
    ONLY signature check — Steam is the signature authority.
    """
    settings = get_settings()

    # --- Local checks (cheap, no network) ---
    #
    # `openid.realm` is request-side only — Steam (per OpenID 2.0 §11.4.2.1)
    # does NOT echo it in the positive-assertion response. The realm-binding
    # defense comes from `openid.return_to` matching exactly: return_to must
    # be within the realm by spec, and return_to IS signed + IS in the
    # callback. Don't reintroduce a realm check against the callback params.

    expected_return_to = f"{settings.steam_openid_return_to}?nonce={expected_nonce}"
    if params.get("openid.return_to") != expected_return_to:
        raise InvalidOpenIdCallback("return_to mismatch")

    if params.get("openid.op_endpoint") != settings.steam_openid_op_endpoint:
        raise InvalidOpenIdCallback("op_endpoint mismatch")

    check_response_nonce_timestamp(params.get("openid.response_nonce", ""))

    signed = extract_signed_fields(params)

    steam_id = parse_claimed_id(signed["claimed_id"])

    # --- Steam check_authentication — the signature round-trip ---

    verify_params = dict(params)
    verify_params["openid.mode"] = "check_authentication"

    response = await http_client.post(
        settings.steam_openid_op_endpoint,
        data=verify_params,
        timeout=10.0,
    )
    response.raise_for_status()

    # Body is key:value lines: `ns:...\nis_valid:true\n`. We look for the
    # exact `is_valid:true` line — substring matching would be foolable.
    is_valid = False
    for line in response.text.splitlines():
        if line.strip() == _IS_VALID_TRUE_LINE:
            is_valid = True
            break
    if not is_valid:
        raise InvalidOpenIdCallback("check_authentication did not return is_valid:true")

    return steam_id
