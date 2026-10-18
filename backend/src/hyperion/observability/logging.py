"""One recursive redaction boundary for structured and standard-library logs."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import sys
from typing import Any

import structlog

SENSITIVE_QUERY_PARAM = re.compile(
    r"""([?&](?:npsso|key|password|token|secret|sig|code|api[_-]?key|nonce|steamids?|cookie|return_to|callback|openid\.[^=&]+|csrf[^=&]*|access_token)=)[^&\s"']+""",
    re.IGNORECASE,
)
_SENSITIVE_KEYS = re.compile(
    r"(?:npsso|credentials|cookie|authorization|csrf|password|secret|api.?key|token|nonce|callback|return.?to|note|feedback.?text|payload|settings|exc_info|exception|steam.?ids?)",
    re.IGNORECASE,
)
_CREDENTIAL_URL = re.compile(r"(://[^:/\s]+:)[^@/\s]+(@)")
_STANDARD = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


def _redact(value: Any, *, depth: int = 0) -> Any:
    if depth > 12:
        return "[bounded]"
    if isinstance(value, dict):
        return {
            str(key): "***"
            if _SENSITIVE_KEYS.search(str(key))
            and not (
                str(key) in {"token_url", "secret_url"}
                and isinstance(item, str)
                and item.startswith("https://")
            )
            else _redact(item, depth=depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item, depth=depth + 1) for item in value[:100]]
    if isinstance(value, str):
        return _CREDENTIAL_URL.sub(r"\1***\2", SENSITIVE_QUERY_PARAM.sub(r"\1***", value))
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return "[redacted-object]"


def mask_query_string(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    return dict(_redact(event_dict))


def operation_fields(*, steam_id: int | None = None, **fields: Any) -> dict[str, Any]:
    allowed = {
        "operation_id",
        "run_id",
        "job_id",
        "version_key",
        "duration_ms",
        "terminal_status",
        "error_category",
        "cache_hit",
        "request_replay",
        "event_replay",
        "quota_spent",
        "failure_without_spend",
        "retry_count",
        "freshness",
        "oldest_job_age_seconds",
        "last_success_age_seconds",
    }
    result = {key: value for key, value in fields.items() if key in allowed}
    if steam_id is not None:
        from hyperion.config import get_settings

        key = get_settings().session_secret.get_secret_value().encode()
        result["user_ref"] = hmac.new(key, str(steam_id).encode(), hashlib.sha256).hexdigest()[:16]
    return result


_SHARED_PROCESSORS: list[Any] = [
    structlog.contextvars.merge_contextvars,
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    mask_query_string,
]


class _SafeJSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            "event": record.getMessage(),
            "level": record.levelname.lower(),
            **{key: value for key, value in record.__dict__.items() if key not in _STANDARD},
        }
        if record.exc_info and record.exc_info[0]:
            event["error_category"] = record.exc_info[0].__name__[:64]
        for processor in _SHARED_PROCESSORS:
            event = processor(None, record.levelname.lower(), event)
        return json.dumps(event, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    # API/worker/server errors share one boundary; exception text is never rendered.
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_SafeJSONFormatter())
    for name in ("hyperion", "uvicorn", "uvicorn.error", "uvicorn.access", "sqlalchemy.engine"):
        logger = logging.getLogger(name)
        logger.handlers = [handler]
        logger.setLevel(logging.WARNING if name == "sqlalchemy.engine" else numeric)
        logger.propagate = False
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    structlog.configure(
        processors=_SHARED_PROCESSORS + [structlog.processors.JSONRenderer()],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )


configure_logging()
