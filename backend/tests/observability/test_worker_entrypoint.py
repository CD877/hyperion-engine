"""Cold-process worker imports must not depend on an earlier API import."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "arguments",
    [
        [
            "-c",
            "from hyperion.sync.worker import run_claimed_job; assert callable(run_claimed_job)",
        ],
        ["-m", "hyperion.sync", "worker", "--help"],
        [
            "-c",
            "from hyperion.ingestion import IngestionReport, ingest_once; "
            "assert callable(ingest_once)",
        ],
    ],
)
def test_worker_cold_process(arguments):
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    result = subprocess.run(
        [sys.executable, *arguments], env=env, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
