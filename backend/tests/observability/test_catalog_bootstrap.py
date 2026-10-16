"""Real guarded SQL proves bootstrap rollback and nonempty refusal."""

import importlib.util
import os
from pathlib import Path

import pytest
from sqlalchemy import func, select

from hyperion.models.catalog_game import CatalogGame
from tests.db_guard import parse_test_database

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "bootstrap", ROOT / "scripts/private_catalog_bootstrap.py"
)
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)
test_spec = importlib.util.spec_from_file_location(
    "bootstrap_inputs", ROOT / "scripts/tests/test_catalog_bootstrap.py"
)
inputs = importlib.util.module_from_spec(test_spec)
test_spec.loader.exec_module(inputs)


async def test_import_is_atomic_and_preserves_unverified_history(db_factory, tmp_path):
    m, c, h = inputs.fixture(tmp_path, [inputs.row()])
    accepted = bootstrap.validate_input(m, c, h, expected_rows=1)
    target = parse_test_database(os.environ)
    async with db_factory.begin() as db:
        await bootstrap.import_rows(db, accepted, target.database)
    async with db_factory() as db:
        row = await db.get(CatalogGame, 1)
        assert row.embedding is not None
        assert row.embedding_encoder_version is None and row.embedding_input_hash is None
        assert row.updated_at.isoformat() == "2026-10-15T12:00:00+00:00"
    async with db_factory.begin() as db:
        with pytest.raises(ValueError, match="fresh_empty"):
            await bootstrap.import_rows(db, accepted, target.database)
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(CatalogGame)) == 1


async def test_late_bad_row_rolls_back_earlier_batches(db_factory, tmp_path):
    rows = [inputs.row(i) for i in range(1, 502)]
    rows[-1]["steam_id"] = 101
    m, c, h = inputs.fixture(tmp_path, rows)
    accepted = bootstrap.validate_input(m, c, h, expected_rows=len(rows))
    target = parse_test_database(os.environ)
    with pytest.raises(ValueError, match="unsupported_catalog_columns"):
        async with db_factory.begin() as db:
            await bootstrap.import_rows(db, accepted, target.database)
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(CatalogGame)) == 0
