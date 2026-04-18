"""HTTP access-log middleware. Emits one structured log event per
request with method, path (no query string), client IP, duration, and
status. Never logs headers, cookies, or request bodies — that's the
body-logging-is-banned posture from the brief.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

_log = structlog.get_logger("hyperion.access")


class AccessLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.monotonic()
        method = request.method
        path = request.url.path  # no query string, to avoid leaking nonces
        client = request.client.host if request.client else None

        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            _log.exception(
                "request.error",
                method=method,
                path=path,
                client=client,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
            )
            raise

        duration_ms = int((time.monotonic() - start) * 1000)
        status = response.status_code
        level = "warning" if status >= 400 else "info"
        getattr(_log, level)(
            "request.complete",
            method=method,
            path=path,
            client=client,
            duration_ms=duration_ms,
            status_code=status,
        )
        return response
