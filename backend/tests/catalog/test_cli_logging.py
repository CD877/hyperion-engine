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


def _leaked_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Send one request with a credential in its URL, as the CLI's root logger (INFO) sees it."""
    caplog.clear()
    transport = httpx.MockTransport(lambda request: httpx.Response(200))
    with caplog.at_level(logging.INFO), httpx.Client(transport=transport) as client:
        client.get("https://provider.test/oauth2/token", params={"client_secret": LEAK})
    return [r.getMessage() for r in caplog.records if LEAK in r.getMessage()]


def test_catalog_cli_logs_no_request_url(caplog: pytest.LogCaptureFixture) -> None:
    httpx_logger = logging.getLogger("httpx")
    saved = httpx_logger.level
    # Importing the API logging module, or this CLI, quiets httpx for the whole process, so an
    # earlier test may already have done it. Start from the library default.
    httpx_logger.setLevel(logging.NOTSET)
    try:
        # Control: at the library default the URL is logged. Without this the assertion below
        # would also pass if httpx stopped logging URLs or caplog stopped seeing them.
        assert len(_leaked_lines(caplog)) == 1

        importlib.reload(importlib.import_module("hyperion.catalog.__main__"))

        assert _leaked_lines(caplog) == []
    finally:
        httpx_logger.setLevel(saved)
