"""Exercise real D0 shell ordering with a fake Docker function, never a daemon."""

import os
import re
import subprocess
from pathlib import Path

import pytest

from tests.e2e_runner import ROOT, bash_path


@pytest.fixture(scope="session", autouse=True)
def private_erasure_journals():
    yield


def test_generated_identity_is_persisted_and_reported_before_compose(tmp_path):
    bash = bash_path()
    scratch = str(tmp_path)
    if os.name == "nt":
        scratch = subprocess.check_output(
            [bash, "-c", 'cygpath -u -- "$1"', "test-path", scratch], text=True
        ).strip()
    script = r"""
docker() {
  if [[ "$1" == compose ]]; then
    [[ "$2" == --env-file && -f "$3" ]] || return 91
    grep -Fx "export HYPERION_TEST_RUN_ID='$HYPERION_TEST_RUN_ID'" "$3" >/dev/null || return 92
    if [[ " $* " == *" up "* ]]; then
      echo FAKE_COMPOSE_UP >&2
      return 37
    fi
    echo FAKE_COMPOSE_DOWN >&2
  fi
}
export -f docker
bash "$1"
"""
    result = subprocess.run(
        [bash, "-c", script, "metadata-test", str(ROOT / "scripts/test-data-up.sh")],
        env=dict(os.environ, TMPDIR=scratch),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 37, result.stderr
    assert result.stdout == ""
    match = re.search(r"^D0 generated run=([0-9a-f]{12}) state=(.+)$", result.stderr, re.M)
    assert match is not None, result.stderr
    assert result.stderr.index(match[0]) < result.stderr.index("FAKE_COMPOSE_UP")
    assert "FAKE_COMPOSE_DOWN" in result.stderr
    assert f"hyperion-test-{match[1]}." in match[2]
    assert list(Path(tmp_path).iterdir()) == []
    assert not re.search(r"[0-9a-f]{48}", result.stdout + result.stderr)
