"""Fail-closed E2E factory boundary; no SQL/provider required by these tests."""

import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def private_erasure_journals():
    """Guard-only tests must not initialize the shared application journal fixture."""
    yield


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


def test_journal_scratch_rejects_missing_unrelated_and_mismatched_paths(tmp_path):
    from types import SimpleNamespace

    from tests.e2e_runner import validate_journal_scratch

    target = SimpleNamespace(run_id="abcdef123456", project="hyperion-test-abcdef123456")
    for env in (
        {},
        {"HYPERION_E2E_SCRATCH_ROOT": str(tmp_path)},
        {
            "HYPERION_E2E_SCRATCH_ROOT": str(tmp_path),
            "ERASURE_JOURNAL_PATH": str(tmp_path / "operator.jsonl"),
            "ERASURE_JOURNAL_COPY_PATH": str(tmp_path / "copy.jsonl"),
        },
    ):
        with pytest.raises(RuntimeError, match="journal|scratch"):
            validate_journal_scratch(env, target)
    assert not list(tmp_path.iterdir())


def test_alembic_preserves_single_src_prepend_without_legacy_warning():
    import warnings
    from pathlib import Path

    from alembic.config import Config

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with warnings.catch_warnings(record=True) as observed:
        warnings.simplefilter("always")
        assert config.get_prepend_sys_paths_list() == ["src"]
    assert not [item for item in observed if "path_separator" in str(item.message)]


def test_owned_journal_layout_refuses_rebound_paths_marker_backups_and_missing_history():
    import json
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    from hyperion.privacy.journal import JournalUnavailable
    from tests.e2e_runner import validate_journal_scratch

    target = SimpleNamespace(run_id="abcdef123456", project="hyperion-test-abcdef123456")
    with tempfile.TemporaryDirectory(prefix="hyperion-e2e-abcdef123456-") as directory:
        root = Path(directory).resolve()
        marker = {
            "run": target.run_id,
            "project": target.project,
            "sentinel": "disposable",
            "version": 1,
        }
        (root / "owner.json").write_text(json.dumps(marker))
        (root / "backups").mkdir()
        env = {
            "HYPERION_E2E_SCRATCH_ROOT": str(root),
            "ERASURE_JOURNAL_PATH": str(root / "primary-mount" / "journal" / "intents.jsonl"),
            "ERASURE_JOURNAL_COPY_PATH": str(root / "copy-mount" / "journal" / "intents.jsonl"),
        }
        assert validate_journal_scratch(env, target, initialized=False) == root
        for key in ("ERASURE_JOURNAL_PATH", "ERASURE_JOURNAL_COPY_PATH"):
            with pytest.raises(RuntimeError, match="journal"):
                validate_journal_scratch(dict(env, **{key: str(root / "operator.jsonl")}), target)
        (root / "owner.json").write_text(json.dumps(dict(marker, run="000000000000")))
        with pytest.raises(RuntimeError, match="ownership"):
            validate_journal_scratch(env, target)
        (root / "owner.json").write_text(json.dumps(marker))
        (root / "backups" / "unrelated-backup").touch()
        with pytest.raises(RuntimeError, match="backup"):
            validate_journal_scratch(env, target)
        (root / "backups" / "unrelated-backup").unlink()
        with pytest.raises(JournalUnavailable):
            validate_journal_scratch(env, target)
