"""Signed login-nonce cookie (SECURITY.md §4.1).

Mitigates login-CSRF and replay. The nonce is:
 - Random (url-safe, 32 bytes of entropy).
 - Tracked in Redis with TTL for atomic consume-once (replay detection).
 - Signed with itsdangerous so the cookie value is tamper-resistant.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from itsdangerous import BadSignature, SignatureExpired, TimestampSigner

from hyperion import redis_client
from hyperion.config import get_settings


class InvalidNonceCookie(Exception):
    """Cookie is missing, tampered, or past its signer TTL."""


class NonceAlreadyConsumed(Exception):
    """Nonce is valid but has been used (replay) or has expired from Redis."""


def _signer() -> TimestampSigner:
    secret = get_settings().nonce_secret.get_secret_value()
    return TimestampSigner(secret, salt="hyperion.nonce")


@dataclass(frozen=True)
class IssuedNonce:
    nonce: str
    cookie_value: str


async def issue() -> IssuedNonce:
    """Mint a fresh login nonce. Stores it in Redis with TTL; returns the
    raw nonce (for embedding in return_to) and the signed cookie value.
    """
    settings = get_settings()
    nonce = secrets.token_urlsafe(32)
    await redis_client.get_redis().set(
        f"nonce:{nonce}",
        "1",
        ex=settings.nonce_ttl_seconds,
    )
    cookie_value = _signer().sign(nonce).decode("utf-8")
    return IssuedNonce(nonce=nonce, cookie_value=cookie_value)


def decode_cookie(cookie_value: str) -> str:
    """Unsign a nonce cookie and return the raw nonce. Raises
    `InvalidNonceCookie` on any signature or signer-TTL failure.
    """
    settings = get_settings()
    try:
        raw = _signer().unsign(
            cookie_value,
            max_age=settings.nonce_ttl_seconds,
        )
    except SignatureExpired as e:
        raise InvalidNonceCookie("nonce cookie expired") from e
    except BadSignature as e:
        raise InvalidNonceCookie("nonce cookie signature invalid") from e
    return raw.decode("utf-8")


async def consume(nonce: str) -> None:
    """Atomically delete the nonce from Redis. Raises `NonceAlreadyConsumed`
    if the key didn't exist (replay or Redis-TTL expiry).
    """
    deleted = await redis_client.get_redis().delete(f"nonce:{nonce}")
    if deleted == 0:
        raise NonceAlreadyConsumed("nonce already consumed or expired")
