"""structlog + stdlib logging config with sensitive-query-param masking.

SECURITY.md §4.3 cites `mask_query_string` by name. It's registered in
the default processor chain here so it's active for every log record,
not defined-but-unregistered. The unit test in
`tests/security/test_no_secret_leak.py` asserts the API key string
never appears in captured log output across happy + failure paths.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

import structlog

# Query params whose values we mask. Matches the `STEAM_API_KEY` pattern
# the ingestion client uses (`?key=<hex>&steamid=...`), plus the obvious
# generic names. Case-insensitive.
SENSITIVE_QUERY_PARAM = re.compile(
    r"([?&](?:key|password|token|secret|sig|code|api[_-]?key)=)[^&\s\"']+",
    re.IGNORECASE,
)


def mask_query_string(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """structlog processor. Replaces sensitive query-string values in any
    string field of the log event with `***`. Non-string fields are
    passed through untouched."""
    for key, value in list(event_dict.items()):
        if isinstance(value, str) and "=" in value:
            event_dict[key] = SENSITIVE_QUERY_PARAM.sub(r"\1***", value)
    return event_dict


_SHARED_PROCESSORS: list[Any] = [
    structlog.contextvars.merge_contextvars,
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    mask_query_string,
]


def configure_logging(level: str = "INFO") -> None:
    """Configure structlog for JSON output on stderr. Safe to call
    repeatedly — structlog.configure is idempotent."""

    structlog.configure(
        processors=_SHARED_PROCESSORS
        + [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO),
        ),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )


# Configure at import time so anyone importing a logger (`structlog.get_logger(...)`)
# gets the masked chain without an explicit configure call. Tests can override
# via `structlog.testing.capture_logs()` or by re-calling configure_logging.
configure_logging()
