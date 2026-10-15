"""Run the actual Bash helpers with every Docker command intercepted."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BASH = (
    str(Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Git/bin/bash.exe")
    if os.name == "nt"
    else shutil.which("bash")
)
MOCK_DOCKER = r"""
docker() {
  printf '%s\n' "$*" >> "$MOCK_DOCKER_LOG"
  case "$1 $2" in
    "ps -aq") kind=containers; status=23 ;;
    "network ls") kind=networks; status=17 ;;
    "volume ls") kind=volumes; status=19 ;;
    *) return 0 ;;
  esac
  if [[ "$kind" == "$MOCK_FAILURE" ]]; then
    echo "MOCK $kind enumeration failed" >&2
    return "$status"
  fi
}
export -f docker
bash "$MOCK_SCRIPT" "$MOCK_STATE"
"""


def run_helper(tmp_path, script, failure):
    state = tmp_path / "test.env"
    state.write_text(
        "export HYPERION_TEST_RUN_ID='0123456789ab'\n"
        "export HYPERION_TEST_PROJECT='hyperion-test-0123456789ab'\n"
        "export HYPERION_TEST_SENTINEL='disposable'\n"
        "export HYPERION_TEST_DB_USER='ht_0123456789ab'\n"
        "export HYPERION_TEST_DB_PASSWORD='synthetic'\n"
        "export HYPERION_TEST_REDIS_PASSWORD='synthetic'\n",
        encoding="utf-8",
        newline="\n",
    )
    log = tmp_path / "docker.log"
    env = dict(
        os.environ,
        MOCK_DOCKER_LOG=log.as_posix(),
        MOCK_FAILURE=failure,
        MOCK_SCRIPT=(ROOT / "scripts" / script).as_posix(),
        MOCK_STATE=state.as_posix(),
        TMPDIR=tmp_path.as_posix(),
    )
    result = subprocess.run(
        [BASH, "-c", MOCK_DOCKER],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return result, state, log.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("failure", ["containers", "networks", "volumes"])
def test_teardown_enumeration_failure_preserves_state(tmp_path, failure):
    result, state, commands = run_helper(tmp_path, "test-data-down.sh", failure)
    assert result.returncode != 0, result.stdout + result.stderr
    assert f"MOCK {failure} enumeration failed" in result.stderr
    assert state.exists()
    assert not any(command.startswith("compose ") for command in commands)


def test_verified_empty_project_teardown_removes_state(tmp_path):
    result, state, commands = run_helper(tmp_path, "test-data-down.sh", "")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not state.exists()
    assert sum(command.startswith("compose ") and " down " in command for command in commands) == 1


@pytest.mark.parametrize("failure", ["containers", "networks"])
def test_provisioning_enumeration_failure_never_starts_compose(tmp_path, failure):
    result, _, commands = run_helper(tmp_path, "test-data-up.sh", failure)
    assert result.returncode != 0
    assert f"MOCK {failure} enumeration failed" in result.stderr
    assert not any(command.startswith("compose ") for command in commands)
    assert len(list(tmp_path.glob("hyperion-test-*.env"))) == 1
