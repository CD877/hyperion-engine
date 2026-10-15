"""Baseline export contract tests; SQL cases use the reviewed D0 boundary."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest
from tests.evaluation.legacy_baseline_runner import load_exporter, run_legacy_sql_cases


def test_coverage_keeps_missing_owned_support_unknown():
    exporter = load_exporter()
    owned = [
        {"app_id": 1, "playtime_forever": 60},
        {"app_id": 2, "playtime_forever": 180},
        {"app_id": 3, "playtime_forever": 360},
    ]
    result = exporter.coverage(owned, {1}, {1, 2})
    assert result["owned_titles"] == 3
    assert result["missing_owned_catalog"] == 1
    assert result["missing_owned_embedding"] == 2
    assert result["catalog_title_fraction"] == pytest.approx(2 / 3)
    assert result["embedding_title_fraction"] == pytest.approx(1 / 3)
    assert result["catalog_playtime_fraction"] == pytest.approx(0.4)
    assert result["embedding_playtime_fraction"] == pytest.approx(0.1)


def test_private_json_replaces_subject_keys_and_embedded_identifier():
    exporter = load_exporter()
    result = exporter.private_value(
        {
            "steam_id": 12345678901234567,
            "note": "seen by 12345678901234567",
            "nested": {"user_steam_id": 12345678901234567},
        },
        12345678901234567,
    )
    assert result == {
        "subject": "subject-1",
        "note": "seen by subject-1",
        "nested": {"subject": "subject-1"},
    }


def test_completed_manifest_hashes_exact_bytes_and_is_written_last(tmp_path):
    exporter = load_exporter()
    writer = exporter.ArtifactWriter(tmp_path, 12345678901234567)
    writer.json("profile.json", {"steam_id": 12345678901234567, "value": 3})
    assert not (tmp_path / "manifest.json").exists()
    manifest = writer.complete({"dataset_version": "synthetic", "status": "complete"})
    stored = json.loads((tmp_path / "manifest.json").read_text())
    assert stored == manifest
    assert (
        stored["files"]["profile.json"]["sha256"]
        == hashlib.sha256((tmp_path / "profile.json").read_bytes()).hexdigest()
    )
    assert stored["files"]["profile.json"]["rows"] == 1


def test_interruption_has_no_completed_manifest(tmp_path):
    exporter = load_exporter()
    writer = exporter.ArtifactWriter(tmp_path, 1)
    with pytest.raises(RuntimeError, match="interrupted"):
        writer.json("profile.json", {"value": 1})
        raise RuntimeError("interrupted")
    assert not (tmp_path / "manifest.json").exists()


def test_export_refuses_directory_with_prior_artifacts(tmp_path):
    exporter = load_exporter()
    (tmp_path / "manifest.json").write_text('{"status":"complete"}')
    with pytest.raises(RuntimeError, match="empty"):
        exporter.ArtifactWriter(tmp_path, 1)


def test_private_destination_access_is_verified(tmp_path):
    exporter = load_exporter()
    result = exporter.restrict_private_directory(tmp_path / "private")
    assert result["verified"] is True
    if sys.platform != "win32":
        assert (tmp_path / "private").stat().st_mode & 0o077 == 0


def test_modified_current_product_source_is_refused():
    exporter = load_exporter()
    with pytest.raises(RuntimeError, match="differs from the original product baseline"):
        exporter.verify_source(Path(__file__).parents[3])


async def test_immutable_legacy_sql_capture_preserves_head_database(db_engine, tmp_path):
    from sqlalchemy import text

    import hyperion

    parent_package = hyperion
    parent_model = sys.modules["hyperion.models.catalog_game"]
    parent_path = tuple(sys.path)
    async with db_engine.connect() as connection:
        before = await connection.scalar(text("SELECT version_num FROM alembic_version"))
        head_database = await connection.scalar(text("SELECT current_database()"))
    assert before != "0009"
    result = run_legacy_sql_cases(Path(__file__).parents[3], tmp_path)
    print(result["output"])
    assert result["returncode"] == 0, result["output"]
    assert result["identity"]["revision"] == "0009"
    assert result["identity"]["database"] != head_database
    assert result["identity"]["source_sha"] == "94e5559f1c0a45e275d0f92435c24511aa4da71a"
    assert result["source_sha"] == result["identity"]["source_sha"]
    generated = Path(result["identity"]["generated_root"])
    basetemp = Path(result["identity"]["basetemp"])
    probe = Path(result["identity"]["containment_probe"])
    captures = [Path(path) for path in result["identity"]["catalog_capture_paths"]]
    assert basetemp == generated / "pytest"
    assert probe.is_relative_to(basetemp)
    assert len(captures) >= 2
    assert all(path.is_relative_to(basetemp) and not path.exists() for path in captures)
    assert not generated.exists() and not basetemp.exists() and not probe.exists()
    assert list(tmp_path.iterdir()) == []
    assert sys.modules["hyperion"] is parent_package
    assert sys.modules["hyperion.models.catalog_game"] is parent_model
    assert tuple(sys.path) == parent_path
    print(
        json.dumps(
            {
                "head_revision": before,
                "legacy_revision": result["identity"]["revision"],
                "databases_distinct": result["identity"]["database"] != head_database,
                "parent_imports_and_path_unchanged": True,
                "temporary_root_cleaned": True,
                "child_captures_contained_and_removed": True,
            }
        )
    )
    async with db_engine.connect() as connection:
        assert await connection.scalar(text("SELECT version_num FROM alembic_version")) == before
        assert await connection.scalar(text("SELECT current_database()")) == head_database


def test_missing_baseline_git_object_fails_before_provisioning(tmp_path):
    import subprocess

    repository = tmp_path / "empty-repository"
    subprocess.run(["git", "init", "--quiet", str(repository)], check=True)
    with pytest.raises(RuntimeError, match="Required baseline Git object"):
        run_legacy_sql_cases(repository, tmp_path / "generated")
    assert not (tmp_path / "generated").exists()


def test_failed_worker_capture_is_contained_and_removed(tmp_path, monkeypatch):
    import subprocess

    from tests.evaluation import legacy_baseline_runner as runner

    real_run = subprocess.run
    captured = {}
    generated_env = {
        "TEST_DATABASE_URL": "postgresql+asyncpg://synthetic:synthetic-secret@127.0.0.1:54321/test",
        "DATABASE_URL": "postgresql+asyncpg://synthetic:synthetic-secret@127.0.0.1:54321/test",
        "TEST_REDIS_URL": "redis://:synthetic-redis-secret@127.0.0.1:54322/0",
        "REDIS_URL": "redis://:synthetic-redis-secret@127.0.0.1:54322/0",
        "HYPERION_TEST_RUN_ID": "synthetic-run",
        "HYPERION_TEST_PROJECT": "synthetic-project",
        "HYPERION_TEST_SENTINEL": "disposable",
        "HYPERION_TEST_DB_USER": "synthetic",
        "HYPERION_TEST_DB_PASSWORD": "synthetic-secret",
        "HYPERION_TEST_REDIS_PASSWORD": "synthetic-redis-secret",
    }

    def fail_worker(command, **kwargs):
        if len(command) > 1 and command[1] == "scripts/test-data-up.sh":
            return subprocess.CompletedProcess(command, 0, "synthetic-state\n", "")
        if len(command) > 3 and command[3] == "baseline-env":
            return subprocess.CompletedProcess(command, 0, json.dumps(generated_env), "")
        if command[:3] == [sys.executable, "-m", "pytest"]:
            assert "--basetemp" in command
            base = Path(command[command.index("--basetemp") + 1]).resolve()
            root = Path(kwargs["env"]["HYPERION_BASELINE_GENERATED_ROOT"]).resolve()
            assert base.is_relative_to(root) and base != root
            base.mkdir(parents=True)
            artifact = base / "synthetic-failed-capture.json"
            artifact.write_text('{"synthetic":true}')
            captured.update(root=root, base=base, artifact=artifact)
            return subprocess.CompletedProcess(
                command, 1, "synthetic worker FAILED: synthetic-secret", ""
            )
        if len(command) > 1 and command[1] == "scripts/test-data-down.sh":
            return subprocess.CompletedProcess(command, 0, "", "")
        return real_run(command, **kwargs)

    monkeypatch.setattr(runner.subprocess, "run", fail_worker)
    result = runner.run_legacy_sql_cases(Path(__file__).parents[3], tmp_path)
    assert result["returncode"] == 1
    assert "synthetic worker FAILED" in result["output"]
    assert "synthetic-secret" not in result["output"]
    assert all(not path.exists() for path in captured.values())
    assert list(tmp_path.iterdir()) == []
