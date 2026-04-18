"""Unit tests for `hyperion.auth.nonce`."""

from __future__ import annotations

import pytest
from fakeredis.aioredis import FakeRedis

from hyperion.auth import nonce


async def test_issue_returns_raw_and_signed_pair() -> None:
    issued = await nonce.issue()
    assert isinstance(issued.nonce, str) and len(issued.nonce) >= 32
    assert isinstance(issued.cookie_value, str)
    assert issued.cookie_value.startswith(issued.nonce)  # TimestampSigner prepends payload


async def test_issue_stores_key_in_redis(fake_redis: FakeRedis) -> None:
    issued = await nonce.issue()
    assert await fake_redis.get(f"nonce:{issued.nonce}") is not None


async def test_decode_cookie_roundtrip() -> None:
    issued = await nonce.issue()
    assert nonce.decode_cookie(issued.cookie_value) == issued.nonce


async def test_decode_cookie_rejects_tampered_payload() -> None:
    issued = await nonce.issue()
    # Mutate one character of the signed-payload portion.
    parts = issued.cookie_value.rsplit(".", 2)
    parts[0] = parts[0][:-1] + ("A" if parts[0][-1] != "A" else "B")
    tampered = ".".join(parts)
    with pytest.raises(nonce.InvalidNonceCookie):
        nonce.decode_cookie(tampered)


async def test_decode_cookie_rejects_foreign_signature() -> None:
    # Wholly invalid cookie string.
    with pytest.raises(nonce.InvalidNonceCookie):
        nonce.decode_cookie("not-a-signed-cookie-at-all")


async def test_consume_deletes_key(fake_redis: FakeRedis) -> None:
    issued = await nonce.issue()
    await nonce.consume(issued.nonce)
    assert await fake_redis.get(f"nonce:{issued.nonce}") is None


async def test_consume_rejects_replay() -> None:
    issued = await nonce.issue()
    await nonce.consume(issued.nonce)
    with pytest.raises(nonce.NonceAlreadyConsumed):
        await nonce.consume(issued.nonce)


async def test_consume_rejects_unknown_nonce() -> None:
    with pytest.raises(nonce.NonceAlreadyConsumed):
        await nonce.consume("never-issued-this")
