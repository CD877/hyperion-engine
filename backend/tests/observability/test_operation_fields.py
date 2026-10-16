"""Secrets must be removed recursively through both production logging paths."""

import io
import json
import logging

import pytest

from hyperion.observability.logging import mask_query_string


@pytest.mark.parametrize(
    "event", ["auth.login.failure", "sync.retry", "event.recorded", "narrator.failure"]
)
def test_recursive_secret_sentinels(event):
    sentinel = "Q2_SENTINEL_NEVER_RENDER"
    value = {
        "event": event,
        "headers": {
            "Cookie": sentinel,
            "Set-Cookie": sentinel,
            "Authorization": sentinel,
            "X-CSRF-Token": sentinel,
        },
        "details": [
            {
                "api_key": sentinel,
                "callback_url": "https://example.test/?nonce=" + sentinel,
                "feedback_note": sentinel,
            }
        ],
        "url": "https://example.test/?nonce=" + sentinel + "&key=" + sentinel,
    }
    safe = mask_query_string(None, "info", value)
    assert sentinel not in json.dumps(safe)
    assert safe["event"] == event


def test_stdlib_and_structlog_use_redacted_json(monkeypatch):
    import structlog

    from hyperion.observability.logging import configure_logging

    stream = io.StringIO()
    monkeypatch.setattr("sys.stderr", stream)
    configure_logging()
    logging.getLogger("hyperion.sync.worker").warning(
        "sync.retry",
        extra={"authorization": "Q2_STD_SENTINEL", "job_id": "job", "terminal_status": "queued"},
    )
    structlog.get_logger().warning(
        "narrator.failure", note="Q2_STRUCT_SENTINEL", operation_id="operation"
    )
    output = stream.getvalue()
    assert "Q2_STD_SENTINEL" not in output
    assert "Q2_STRUCT_SENTINEL" not in output
    records = [json.loads(line) for line in output.splitlines()]
    assert any(r.get("job_id") == "job" for r in records)
    assert any(r.get("operation_id") == "operation" for r in records)


def test_operation_reference_is_stable_pseudonym(monkeypatch):
    from hyperion.observability.logging import operation_fields

    monkeypatch.setenv("SESSION_SECRET", "q2-reference-secret-" * 3)
    from hyperion.config import get_settings

    get_settings.cache_clear()
    fields = operation_fields(
        steam_id=123456,
        operation_id="op",
        run_id="run",
        terminal_status="succeeded",
        duration_ms=12,
    )
    assert fields["user_ref"] == operation_fields(steam_id=123456)["user_ref"]
    assert "123456" not in json.dumps(fields)
    assert fields["operation_id"] == "op"
    get_settings.cache_clear()


def test_server_exception_records_use_bounded_category(monkeypatch):
    from hyperion.observability.logging import configure_logging

    stream = io.StringIO()
    monkeypatch.setattr("sys.stderr", stream)
    configure_logging()
    error = ValueError("Q2_EXCEPTION_PAYLOAD_SENTINEL")
    logging.getLogger("uvicorn.error").error(
        "Exception in ASGI application", exc_info=(ValueError, error, None)
    )
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert any(record.get("error_category") == "ValueError" for record in records)
    assert "Q2_EXCEPTION_PAYLOAD_SENTINEL" not in stream.getvalue()


def test_legacy_owner_fields_and_provider_query_do_not_emit_raw_identity():
    secret_owner = "76561198000000001"
    value = mask_query_string(
        None,
        "warning",
        {"steam_id": int(secret_owner), "url": "https://example.test/?steamid=" + secret_owner},
    )
    assert secret_owner not in json.dumps(value)
