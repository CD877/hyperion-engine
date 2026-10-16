from collections.abc import Awaitable
from typing import cast

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from hyperion.db import get_sessionmaker
from hyperion.redis_client import get_redis

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz() -> JSONResponse:
    checks: dict[str, str] = {}

    try:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:
        checks["postgres"] = f"error: {exc.__class__.__name__}"

    try:
        pong = await cast(Awaitable[bool], get_redis().ping())
        checks["redis"] = "ok" if pong else "error: no pong"
    except Exception as exc:
        checks["redis"] = f"error: {exc.__class__.__name__}"

    try:
        import asyncio

        from hyperion.privacy.journal import get_journal

        await asyncio.to_thread(get_journal().check)
        checks["privacy"] = "ok"
    except Exception:
        checks["privacy"] = "error: privacy_unavailable"

    all_ok = all(v == "ok" for v in checks.values())
    return JSONResponse(
        status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "ok" if all_ok else "degraded", "checks": checks},
    )
