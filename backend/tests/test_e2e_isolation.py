"""Fail-closed E2E factory boundary; no SQL/provider required by these tests."""

import os

import pytest


@pytest.mark.parametrize(
    "updates",
    [
        {"TEST_DATABASE_URL": ""},
        {"TEST_DATABASE_URL": "postgresql+asyncpg://test:test@db/hyperion"},
        {"HYPERION_TEST_SENTINEL": ""},
        {"HYPERION_TEST_PROJECT": "hyperion"},
    ],
)
def test_factory_rejects_unsafe_target_before_app_or_connection(monkeypatch, updates):
    from tests.e2e_provider_app import create_test_app

    for name in tuple(os.environ):
        if name.startswith("HYPERION_TEST_") or name.startswith("TEST_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HYPERION_TEST_RUN_ID", "abcdef123456")
    monkeypatch.setenv("HYPERION_TEST_PROJECT", "hyperion-test-abcdef123456")
    monkeypatch.setenv("HYPERION_TEST_SENTINEL", "disposable")
    monkeypatch.setenv(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://ht_abcdef123456:synthetic@127.0.0.1:15432/hyperion_test_abcdef123456",
    )
    for name, value in updates.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match="(?i)test|disposable|isolated"):
        create_test_app()


def test_production_has_no_test_routes():
    from hyperion.main import create_app

    assert not any(route.path.startswith("/__test") for route in create_app().routes)


def test_runner_rejects_colliding_loopback_port():
    import socket

    from tests.e2e_runner import check_ports

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with pytest.raises(RuntimeError, match="occupied"):
            check_ports([listener.getsockname()[1]])


def test_provider_verifies_exact_callback_params_including_nonce():
    import httpx

    from tests.e2e_provider_app import verify_provider

    endpoint = "http://127.0.0.1:18000/__test/provider"
    assertion = {
        "openid.sig": "synthetic-assertion",
        "openid.mode": "id_res",
        "openid.return_to": "http://127.0.0.1:18000/auth/steam/callback?nonce=synthetic-nonce",
    }
    issued = {assertion["openid.sig"]: assertion}
    payload = dict(assertion, nonce="synthetic-nonce")
    payload["openid.mode"] = "check_authentication"
    response = verify_provider(httpx.Request("POST", endpoint, data=payload), issued, endpoint)
    assert response.status_code == 200
    for bad in (dict(payload, nonce="wrong"), dict(payload, extra="unexpected")):
        with pytest.raises(RuntimeError, match="Unmatched"):
            verify_provider(httpx.Request("POST", endpoint, data=bad), issued, endpoint)
    with pytest.raises(RuntimeError, match="Unmatched"):
        verify_provider(
            httpx.Request("POST", "https://steamcommunity.com", data=payload), issued, endpoint
        )


def test_redis_requires_exact_d0_labels_and_exclusive_loopback_binding():
    from types import SimpleNamespace

    from tests.e2e_provider_app import confirm_redis_target

    target = SimpleNamespace(run_id="abcdef123456", project="hyperion-test-abcdef123456")
    labels = {
        "com.docker.compose.project": target.project,
        "com.docker.compose.service": "redis",
        "io.hyperion.test.run": target.run_id,
        "io.hyperion.test.sentinel": "disposable",
    }
    metadata = {
        "Config": {"Labels": labels},
        "NetworkSettings": {"Ports": {"6379/tcp": [{"HostIp": "127.0.0.1", "HostPort": "15433"}]}},
    }
    confirm_redis_target(target, 15433, metadata)
    for key in labels:
        changed = dict(labels, **{key: "unverified"})
        with pytest.raises(RuntimeError, match="Redis"):
            confirm_redis_target(target, 15433, dict(metadata, Config={"Labels": changed}))
    with pytest.raises(RuntimeError, match="Redis"):
        confirm_redis_target(target, 15434, metadata)
