"""The catalog command line never logs a request URL.

Its commands call providers through httpx, which logs every request URL at INFO. A URL can
carry a credential in its query string, and an operator's captured output is not a secret
store. The API and worker quiet the same logger in `observability.logging`.
"""

from __future__ import annotations

import importlib
import logging

import httpx
import pytest

LEAK = "MUST-NOT-REACH-A-LOG"


def test_catalog_cli_logs_no_request_url(caplog: pytest.LogCaptureFixture) -> None:
    httpx_logger = logging.getLogger("httpx")
    saved = httpx_logger.level
    # Another test may have imported the API logging boundary, which quiets httpx for the
    # whole process. Start from the library default so this test judges the CLI alone.
    httpx_logger.setLevel(logging.NOTSET)
    try:
        importlib.reload(importlib.import_module("hyperion.catalog.__main__"))
        transport = httpx.MockTransport(lambda request: httpx.Response(200))
        # The CLI runs with the root logger at INFO.
        with caplog.at_level(logging.INFO), httpx.Client(transport=transport) as client:
            client.get("https://provider.test/oauth2/token", params={"client_secret": LEAK})
    finally:
        httpx_logger.setLevel(saved)

    assert [r.getMessage() for r in caplog.records if LEAK in r.getMessage()] == []
