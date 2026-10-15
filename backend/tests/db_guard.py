"""Fail-closed identity boundary shared by disposable SQL and E2E tooling."""

import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class UnsafeTestDatabase(RuntimeError):
    """The caller has not proved this is the dedicated disposable target."""


@dataclass(frozen=True)
class TestDatabase:
    url: str = field(repr=False)
    run_id: str
    project: str
    database: str
    port: int


def parse_test_database(env: Mapping[str, str]) -> TestDatabase:
    """Validate before creating an engine; never infer from DATABASE_URL or .env."""
    run_id = env.get("HYPERION_TEST_RUN_ID", "")
    project = env.get("HYPERION_TEST_PROJECT", "")
    if (
        not re.fullmatch(r"[0-9a-f]{12}", run_id)
        or project != f"hyperion-test-{run_id}"
        or env.get("HYPERION_TEST_SENTINEL") != "disposable"
    ):
        raise UnsafeTestDatabase("Explicit matching disposable test run/project/sentinel required")
    raw = env.get("TEST_DATABASE_URL", "")
    try:
        url = make_url(raw)
        port = url.port
    except (ArgumentError, ValueError):
        raise UnsafeTestDatabase("Explicit valid TEST_DATABASE_URL required") from None
    if (
        url.drivername != "postgresql+asyncpg"
        or url.host != "127.0.0.1"
        or port is None
        or not 1024 <= port <= 65535
        or port == 5432
        or url.database != f"hyperion_test_{run_id}"
        or url.username != f"ht_{run_id}"
        or not url.password
        or url.query
    ):
        raise UnsafeTestDatabase("Refusing nonmatching isolated test database URL")
    return TestDatabase(raw, run_id, project, url.database, port)


def confirm_compose_identity(target: TestDatabase, metadata: Mapping) -> None:
    """Require the actual Docker target's labels and exclusive loopback binding."""
    labels = metadata.get("Config", {}).get("Labels", {})
    ports = metadata.get("NetworkSettings", {}).get("Ports", {})
    if (
        labels.get("com.docker.compose.project") != target.project
        or labels.get("com.docker.compose.service") != "postgres"
        or labels.get("io.hyperion.test.run") != target.run_id
        or labels.get("io.hyperion.test.sentinel") != "disposable"
        or ports.get("5432/tcp") != [{"HostIp": "127.0.0.1", "HostPort": str(target.port)}]
    ):
        raise UnsafeTestDatabase("Docker project/run/sentinel/port identity mismatch")


def verify_compose_target(target: TestDatabase) -> None:
    """Inspect only project-scoped containers; no SQL connection occurs here."""
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            f"label=com.docker.compose.project={target.project}",
            "--filter",
            "label=com.docker.compose.service=postgres",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    containers = result.stdout.split()
    if len(containers) != 1:
        raise UnsafeTestDatabase("Exactly one dedicated test Postgres container required")
    result = subprocess.run(
        ["docker", "inspect", containers[0]],
        check=True,
        capture_output=True,
        text=True,
    )
    confirm_compose_identity(target, json.loads(result.stdout)[0])


def confirm_database_identity(target: TestDatabase, observed: Sequence) -> None:
    if tuple(observed) != (target.database, target.run_id, target.project, "disposable"):
        raise UnsafeTestDatabase("Connected database does not match disposable run identity")
