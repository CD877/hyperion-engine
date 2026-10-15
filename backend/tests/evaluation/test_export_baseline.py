"""Baseline export contract tests; SQL cases use the reviewed D0 boundary."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

MODULE = Path(__file__).parents[2] / "evaluation" / "export_baseline.py"


def load_exporter():
    spec = importlib.util.spec_from_file_location("export_baseline", MODULE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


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


@pytest.fixture(scope="session")
def db_migration_target():
    return "0009"


@pytest.fixture
async def baseline_db(db_factory):
    from datetime import UTC, datetime

    from hyperion.models import (
        CatalogGame,
        ExcludedGame,
        GameAchievementPct,
        OwnedGame,
        PlatformIdentity,
        PlayerUnlock,
        PlaytimeSnapshot,
        RecommendationFeedback,
    )

    now = datetime(2026, 1, 1, tzinfo=UTC)
    async with db_factory() as session:
        session.add_all(
            [
                CatalogGame(
                    app_id=1,
                    name="Owned Fighter",
                    tags={"Fighting": 10},
                    positive=100,
                    embedding=[1.0] + [0.0] * 383,
                ),
                CatalogGame(app_id=2, name="Unembedded", tags={}, positive=100, embedding=None),
                CatalogGame(
                    app_id=3,
                    name="Minority RPG",
                    tags={"JRPG": 10},
                    positive=100,
                    embedding=[0.5, 0.5] + [0.0] * 382,
                ),
                # Far beyond the 200-item legacy retrieval limit; all must be exported.
                *[
                    CatalogGame(
                        app_id=app_id,
                        name=f"Catalog {app_id}",
                        tags={"Strategy": 1},
                        positive=100,
                        embedding=[1.0] + [0.0] * 383,
                    )
                    for app_id in range(10, 1015)
                ],
                OwnedGame(steam_id=76561190000000001, app_id=1, playtime_forever=600),
                OwnedGame(steam_id=76561190000000001, app_id=2, playtime_forever=60),
                OwnedGame(steam_id=76561190000000001, app_id=999999, playtime_forever=30),
                OwnedGame(steam_id=76561190000000002, app_id=3, playtime_forever=888),
                PlayerUnlock(
                    steam_id=76561190000000001,
                    source="steam",
                    source_game_key="1",
                    api_name="won",
                    achieved=True,
                    unlock_time=now,
                ),
                PlayerUnlock(
                    steam_id=76561190000000002,
                    source="steam",
                    source_game_key="3",
                    api_name="unrelated-user-unlock",
                    achieved=True,
                ),
                PlaytimeSnapshot(
                    steam_id=76561190000000001, app_id=1, snapshot_at=now, playtime_forever=600
                ),
                PlaytimeSnapshot(
                    steam_id=76561190000000002, app_id=3, snapshot_at=now, playtime_forever=888
                ),
                ExcludedGame(
                    steam_id=76561190000000001,
                    app_id=3,
                    platform="console",
                    notes="not-needed-note",
                ),
                ExcludedGame(
                    steam_id=76561190000000002, app_id=999, platform="unrelated-user-platform"
                ),
                PlatformIdentity(
                    user_steam_id=76561190000000001,
                    platform="psn",
                    external_id="private-external",
                    auth_payload_encrypted=b"never-export-token",
                    token_expires_at=now,
                ),
                PlatformIdentity(
                    user_steam_id=76561190000000002, platform="xbox", external_id="unrelated-user"
                ),
                GameAchievementPct(app_id=1, api_name="won", percent=15),
                GameAchievementPct(app_id=3, api_name="unrelated-pct", percent=90),
                RecommendationFeedback(
                    user_steam_id=76561190000000001,
                    app_id=3,
                    mode="playstyle",
                    rank=1,
                    score=0.9,
                    verdict="buy_or_wishlist",
                    shown_reason="fixture",
                    user_action="interested",
                    feedback_note="not-needed-feedback",
                ),
                RecommendationFeedback(
                    user_steam_id=76561190000000002,
                    app_id=999,
                    mode="mood",
                    rank=9,
                    score=0.1,
                    verdict="wait_for_sale",
                    shown_reason="unrelated-user-feedback",
                    user_action="bad_pick",
                ),
            ]
        )
        await session.commit()
    return db_factory.kw["bind"]


async def test_export_sql_full_universe_privacy_and_manifest(baseline_db, tmp_path):
    exporter = load_exporter()
    out = tmp_path / "capture"
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    connections = set()

    def record_connection(connection, _cursor, _statement, _parameters, _context, _many):
        connections.add(id(connection.connection.dbapi_connection))

    event.listen(Engine, "before_cursor_execute", record_connection)
    try:
        manifest = await exporter.export_baseline(
            baseline_db.url.render_as_string(hide_password=False),
            76561190000000001,
            out,
            source_root=Path(__file__).parents[3],
        )
    finally:
        event.remove(Engine, "before_cursor_execute", record_connection)
    assert len(connections) == 1
    catalog = [json.loads(line) for line in (out / "catalog.jsonl").read_text().splitlines()]
    assert len(catalog) == 1008
    assert {row["app_id"] for row in catalog} >= {2, 3, 1014}
    assert next(row for row in catalog if row["app_id"] == 2)["embedding"] is None
    assert manifest["status"] == "complete"
    assert manifest["schema_revision"] == "0009"
    assert manifest["source_sha"] == "94e5559f1c0a45e275d0f92435c24511aa4da71a"
    assert manifest["profile_snapshot_ids"] == []
    assert manifest["source_columns"]["platform_identities"] == [
        "platform",
        "created_at",
        "updated_at",
    ]
    for name, details in manifest["files"].items():
        assert details["sha256"] == hashlib.sha256((out / name).read_bytes()).hexdigest()
    for table, count in [
        ("owned_games", 3),
        ("player_unlocks", 1),
        ("playtime_snapshots", 1),
        ("excluded_games", 1),
        ("platform_identities", 1),
        ("recommendation_feedback", 1),
        ("game_achievement_pcts", 1),
    ]:
        rows = json.loads((out / f"{table}.json").read_text())
        assert len(rows) == count
        if table != "game_achievement_pcts":
            assert all(row["subject"] == "subject-1" for row in rows)
    all_bytes = b"".join(path.read_bytes() for path in out.iterdir())
    for absent in [
        b"unrelated-user",
        b"never-export-token",
        b"private-external",
        b"token_expires_at",
        b"not-needed-note",
        b"not-needed-feedback",
        b"postgresql",
        b"steam_id",
    ]:
        # Manifest declares omitted column names as provenance; payloads never carry them.
        if absent == b"token_expires_at":
            assert absent not in (out / "platform_identities.json").read_bytes()
        else:
            assert absent not in all_bytes
    for mode in ("similar", "playstyle", "mood"):
        assert len(json.loads((out / f"legacy_{mode}_top20.json").read_text())) == 20
        assert (out / f"legacy_{mode}_decision_report.json").exists()
    channels = json.loads((out / "legacy_channel_inputs.json").read_text())["channels"]
    assert len(channels["recommendation/playstyle"][0]["candidate_ids"]) == 200
    assert len(json.loads((out / "familiar_only.json").read_text())["all_candidates"]) == 1005
    coverage = json.loads((out / "coverage.json").read_text())
    assert coverage["missing_owned_catalog"] == 1
    assert coverage["missing_owned_embedding"] == 2


async def test_snapshot_rejects_accidental_write_at_database_boundary(baseline_db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    exporter = load_exporter()
    async with exporter.readonly_snapshot(baseline_db) as connection:
        assert await connection.scalar(text("SHOW transaction_isolation")) == "repeatable read"
        with pytest.raises(DBAPIError, match="read-only"):
            await connection.execute(
                text("INSERT INTO catalog_games (app_id, name) VALUES (987654, 'accidental')")
            )


async def test_export_refuses_newer_schema_without_manifest(baseline_db, tmp_path):
    from sqlalchemy import text

    exporter = load_exporter()
    async with baseline_db.begin() as connection:
        await connection.execute(text("UPDATE alembic_version SET version_num = '0010'"))
    try:
        with pytest.raises(RuntimeError, match="schema0009"):
            await exporter.export_baseline(
                baseline_db.url.render_as_string(hide_password=False),
                76561190000000001,
                tmp_path / "newer",
                source_root=Path(__file__).parents[3],
            )
        assert not (tmp_path / "newer" / "manifest.json").exists()
    finally:
        async with baseline_db.begin() as connection:
            await connection.execute(text("UPDATE alembic_version SET version_num = '0009'"))


async def test_interrupted_sql_export_never_completes(baseline_db, tmp_path, monkeypatch):
    exporter = load_exporter()

    async def interrupted(*args, **kwargs):
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr(exporter, "capture_legacy", interrupted)
    with pytest.raises(RuntimeError, match="synthetic interruption"):
        await exporter.export_baseline(
            baseline_db.url.render_as_string(hide_password=False),
            76561190000000001,
            tmp_path / "interrupted",
            source_root=Path(__file__).parents[3],
        )
    assert (tmp_path / "interrupted" / "catalog.jsonl").exists()
    assert not (tmp_path / "interrupted" / "manifest.json").exists()


def test_private_destination_access_is_verified(tmp_path):
    exporter = load_exporter()
    result = exporter.restrict_private_directory(tmp_path / "private")
    assert result["verified"] is True
    if sys.platform != "win32":
        assert (tmp_path / "private").stat().st_mode & 0o077 == 0
