"""Bounded access events: no request headers, query, body or exception text."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

_log = structlog.get_logger("hyperion.access")


class AccessLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.monotonic()
        context = structlog.contextvars.bind_contextvars(operation_id=str(uuid4()))
        try:
            response = await call_next(request)
            status = response.status_code
            getattr(_log, "warning" if status >= 400 else "info")(
                "request.complete",
                method=request.method,
                path=request.url.path,
                duration_ms=int((time.monotonic() - start) * 1000),
                status_code=status,
                terminal_status="succeeded" if status < 400 else "rejected",
            )
            return response
        except Exception as exc:
            _log.error(
                "request.error",
                method=request.method,
                path=request.url.path,
                duration_ms=int((time.monotonic() - start) * 1000),
                terminal_status="failed",
                error_category=type(exc).__name__[:64],
            )
            raise
        finally:
            structlog.contextvars.reset_contextvars(**context)
