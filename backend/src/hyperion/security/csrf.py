"""CSRF protection — synchronizer-token pattern.

SECURITY.md §4.7: `mint_token` + `require_csrf` are cited by name. The
token is an HMAC over the session_id keyed by `csrf_secret`. Deterministic
per session — no Redis, no state — and served to the frontend via
`GET /api/csrf`. The frontend stores it in memory and echoes it in
`X-CSRF-Token` on every non-GET request; `require_csrf` validates the
echo.

CSRF tokens are defence-in-depth over SameSite=Lax on the session cookie
(4.8). SameSite blocks naive cross-origin form posts; CSRF tokens close
the residual gaps (subdomain takeover, credentialed fetch from a
permitted origin, browser extensions).
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from hyperion.auth.deps import require_session
from hyperion.auth.session import CurrentUser
from hyperion.config import get_settings

router = APIRouter(prefix="/api", tags=["security"])


def mint_token(session_id: str) -> str:
    """Return the canonical CSRF token for this session. Deterministic
    HMAC-SHA256 keyed by csrf_secret, hex-encoded. Deterministic means
    any request carrying a valid session cookie can compute the same
    value — which the attacker can't, because they'd need the session
    cookie itself, and if they had that, CSRF isn't their easiest path."""
    secret = get_settings().csrf_secret.get_secret_value().encode()
    mac = hmac.new(secret, session_id.encode(), hashlib.sha256)
    return mac.hexdigest()


async def require_csrf(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require_session)],
) -> CurrentUser:
    """Validate X-CSRF-Token against the expected value for this session.
    Returns the authenticated CurrentUser on success so routes can use
    this as a single dep instead of stacking require_session + require_csrf.
    """
    provided = request.headers.get("X-CSRF-Token", "")
    expected = mint_token(current_user.session_id)
    if not hmac.compare_digest(expected, provided):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF verification failed",
        )
    return current_user


@router.get("/csrf")
async def csrf(
    current_user: Annotated[CurrentUser, Depends(require_session)],
) -> dict[str, str]:
    """Return the CSRF token for the caller's session. The frontend
    calls this once after login and caches the token in memory; every
    mutating request attaches it as `X-CSRF-Token`.
    """
    return {"token": mint_token(current_user.session_id)}
