"""Reuse only the authorized existing Steam key after stopping this private app."""

import argparse
from io import StringIO
import os
from pathlib import Path
import re
import subprocess
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-env", default="X:/Projects/Hyperion/backend/.env")
    parser.add_argument(
        "--private-env",
        default=os.environ.get("PRIVATE_ENV_FILE"),
        required=not bool(os.environ.get("PRIVATE_ENV_FILE")),
    )
    args = parser.parse_args()
    config_path = Path(args.private_env)
    values = dict(
        line.split("=", 1)
        for line in config_path.read_text().splitlines()
        if line and not line.startswith("#")
    )
    project = values["PRIVATE_PROJECT"]
    if not re.fullmatch("hyperion-private-[0-9a-f]{12}", project):
        raise ValueError("explicit_private_project")
    runtime = Path(values["PRIVATE_RUNTIME_ENV"])
    if (
        runtime.parent.resolve() != config_path.parent.resolve()
        or runtime.name != "runtime.env"
    ):
        raise ValueError("private_runtime_path")
    task = project.removeprefix("hyperion-private-")
    if (runtime.parent / ".hyperion-owned-task").read_text() != task:
        raise ValueError("private_runtime_owner_marker")
    command = [
        "docker",
        "compose",
        "--env-file",
        str(config_path),
        "-p",
        project,
        "-f",
        str(ROOT / "infra/docker-compose.yml"),
        "-f",
        str(ROOT / "infra/docker-compose.private.yml"),
        "ps",
        "--status",
        "running",
        "--services",
    ]
    running = subprocess.run(
        command, capture_output=True, text=True, check=True
    ).stdout.split()
    if set(running) & {"api", "worker"}:
        raise ValueError("stop_private_api_worker_first")
    source = Path(args.source_env)
    before = source.stat()
    steam_key = None
    with source.open(encoding="utf-8") as handle:
        for line in handle:
            if re.match(r"^\s*STEAM_API_KEY\s*=", line):
                steam_key = dotenv_values(stream=StringIO(line)).get("STEAM_API_KEY")
                break
    if (
        not steam_key
        or len(steam_key) < 16
        or steam_key.startswith("ENC[")
        or any(c in steam_key for c in "\r\n")
    ):
        raise ValueError("existing_steam_key_unusable")
    lines = runtime.read_text().splitlines()
    lines = [line for line in lines if not line.startswith("STEAM_API_KEY=")]
    lines.append("STEAM_API_KEY=" + steam_key)
    runtime.write_text("\n".join(lines) + "\n")
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("source_changed_during_reuse")
    print(
        "private_steam_key_reuse: PASS (protected target only; provider validity not asserted)"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("private_steam_key_reuse: FAILED " + type(exc).__name__)
