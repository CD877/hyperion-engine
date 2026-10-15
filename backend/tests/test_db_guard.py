"""Pure safety checks: these tests must never need Docker or PostgreSQL."""

import pytest
from sqlalchemy.engine import make_url

from tests.db_guard import UnsafeTestDatabase, confirm_database_identity, parse_test_database

RUN = "0123456789ab"


def guard_env(**changes):
    env = {
        "TEST_DATABASE_URL": f"postgresql+asyncpg://ht_{RUN}:synthetic@127.0.0.1:49152/hyperion_test_{RUN}",
        "HYPERION_TEST_RUN_ID": RUN,
        "HYPERION_TEST_PROJECT": f"hyperion-test-{RUN}",
        "HYPERION_TEST_SENTINEL": "disposable",
    }
    env.update(changes)
    return env


def test_accepts_exact_disposable_identity():
    target = parse_test_database(guard_env())
    assert target.database == f"hyperion_test_{RUN}"
    assert target.project == f"hyperion-test-{RUN}"
    assert target.port == 49152


@pytest.mark.parametrize(
    "database",
    [
        "hyperion",
        "hyperion_test",
        "other_test_0123456789ab",
        "hyperion_test_ffffffffffff",
        "hyperion_test_0123456789AB",
    ],
)
def test_rejects_live_generic_and_mismatched_database(database):
    env = guard_env()
    url = make_url(env["TEST_DATABASE_URL"]).set(database=database)
    env["TEST_DATABASE_URL"] = url.render_as_string(hide_password=False)
    with pytest.raises(UnsafeTestDatabase):
        parse_test_database(env)


@pytest.mark.parametrize(
    "key,value",
    [
        ("TEST_DATABASE_URL", ""),
        ("HYPERION_TEST_RUN_ID", ""),
        ("HYPERION_TEST_RUN_ID", "ffffffffffff"),
        ("HYPERION_TEST_PROJECT", "hyperion"),
        ("HYPERION_TEST_PROJECT", "hyperion-test-ffffffffffff"),
        ("HYPERION_TEST_SENTINEL", ""),
        ("HYPERION_TEST_SENTINEL", "production"),
    ],
)
def test_rejects_missing_or_mismatched_metadata(key, value):
    with pytest.raises(UnsafeTestDatabase):
        parse_test_database(guard_env(**{key: value}))


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://ht_0123456789ab:synthetic@production:49152/hyperion_test_0123456789ab",
        "postgresql+asyncpg://ht_0123456789ab:synthetic@127.0.0.1:5432/hyperion_test_0123456789ab",
        "postgresql+asyncpg://ht_0123456789ab:synthetic@127.0.0.1/hyperion_test_0123456789ab",
        "postgresql+asyncpg://hyperion:hyperion@127.0.0.1:49152/hyperion_test_0123456789ab",
        "postgresql+asyncpg://ht_0123456789ab:synthetic@127.0.0.1:49152/hyperion_test_0123456789ab?host=production",
        "sqlite:///hyperion_test_0123456789ab",
        "not-a-dsn",
    ],
)
def test_rejects_unsafe_connection_parameters(url):
    with pytest.raises(UnsafeTestDatabase):
        parse_test_database(guard_env(TEST_DATABASE_URL=url))


def test_checks_database_resident_identity():
    target = parse_test_database(guard_env())
    confirm_database_identity(target, (target.database, RUN, target.project, "disposable"))
    for observed in [
        ("hyperion", RUN, target.project, "disposable"),
        (target.database, "ffffffffffff", target.project, "disposable"),
        (target.database, RUN, "hyperion", "disposable"),
        (target.database, RUN, target.project, None),
    ]:
        with pytest.raises(UnsafeTestDatabase):
            confirm_database_identity(target, observed)


def container_metadata():
    return {
        "Config": {
            "Labels": {
                "com.docker.compose.project": f"hyperion-test-{RUN}",
                "com.docker.compose.service": "postgres",
                "io.hyperion.test.run": RUN,
                "io.hyperion.test.sentinel": "disposable",
            }
        },
        "NetworkSettings": {
            "Ports": {
                "5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "49152"}],
            }
        },
    }


def test_compose_identity_and_binding_must_match():
    from tests.db_guard import confirm_compose_identity

    target = parse_test_database(guard_env())
    confirm_compose_identity(target, container_metadata())
    metadata = container_metadata()
    metadata["Config"]["Labels"]["com.docker.compose.project"] = "hyperion"
    with pytest.raises(UnsafeTestDatabase):
        confirm_compose_identity(target, metadata)


@pytest.mark.parametrize(
    "binding",
    [
        [{"HostIp": "0.0.0.0", "HostPort": "49152"}],
        [{"HostIp": "127.0.0.1", "HostPort": "5432"}],
        [],
    ],
)
def test_compose_binding_must_be_exact(binding):
    from tests.db_guard import confirm_compose_identity

    metadata = container_metadata()
    metadata["NetworkSettings"]["Ports"]["5432/tcp"] = binding
    with pytest.raises(UnsafeTestDatabase):
        confirm_compose_identity(parse_test_database(guard_env()), metadata)
