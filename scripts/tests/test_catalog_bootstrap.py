"""Catalog bootstrap inputs must be bounded public data with pinned provenance."""

import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "private_catalog_bootstrap.py"
spec = importlib.util.spec_from_file_location("catalog_bootstrap", MODULE)
bootstrap = importlib.util.module_from_spec(spec)
if MODULE.exists():
    spec.loader.exec_module(bootstrap)


def row(app_id=1):
    return {
        "app_id": app_id,
        "name": "Synthetic",
        "tags": {"Strategy": 2},
        "positive": 90,
        "negative": 10,
        "owners_min": 100,
        "avg_playtime_forever": 0,
        "cover_url": "",
        "hltb_main_hours": None,
        "hltb_extra_hours": None,
        "hltb_completionist_hours": None,
        "embedding": [0.0] * 384,
        "igdb_game_id": None,
        "igdb_external_game_id": None,
        "seeded_at": "2026-10-15T12:00:00+00:00",
        "updated_at": "2026-10-15T12:00:00+00:00",
    }


def fixture(folder, rows, *, rows_count=None):
    catalog = folder / "catalog.jsonl"
    catalog.write_text("".join(json.dumps(r) + "\n" for r in rows))
    data = catalog.read_bytes()
    manifest = folder / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "status": "complete",
                "schema_revision": "0009",
                "source_sha": "94e5559f1c0a45e275d0f92435c24511aa4da71a",
                "as_of": "2026-10-15T20:43:15.659898+00:00",
                "files": {
                    "catalog.jsonl": {
                        "rows": rows_count if rows_count is not None else len(rows),
                        "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                },
            }
        )
    )
    return manifest, catalog, hashlib.sha256(manifest.read_bytes()).hexdigest()


class CatalogInputs(unittest.TestCase):
    def test_public_input_preserves_unknown_vector_provenance(self):
        self.assertTrue(
            hasattr(bootstrap, "validate_input"), "catalog bootstrap validator missing"
        )
        with tempfile.TemporaryDirectory() as temp:
            m, c, h = fixture(Path(temp), [row()])
            accepted = bootstrap.validate_input(m, c, h, expected_rows=1)
            loaded = list(bootstrap.iter_catalog(accepted))
            self.assertIsNone(loaded[0]["embedding_encoder_version"])
            self.assertIsNone(loaded[0]["embedding_input_hash"])
            self.assertEqual(
                loaded[0]["updated_at"].isoformat(), "2026-10-15T12:00:00+00:00"
            )

    def test_schema_valid_empty_name_retains_value_and_minimal_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            m, c, h = fixture(Path(temp), [{**row(), "name": ""}])
            accepted = bootstrap.validate_input(m, c, h, expected_rows=1)
            loaded = list(bootstrap.iter_catalog(accepted))
            self.assertEqual(loaded[0]["name"], "")
            self.assertEqual(loaded[0]["metadata_status"], "minimal")

    def test_negative_hash_path_columns_and_row_count(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            m, c, h = fixture(folder, [row()])
            with self.assertRaises(ValueError):
                bootstrap.validate_input(m, c, "0" * 64, expected_rows=1)
            with self.assertRaises(ValueError):
                bootstrap.validate_input(
                    m, folder / "../catalog.jsonl", h, expected_rows=1
                )
            m, c, h = fixture(folder, [{**row(), "steam_id": 101}])
            with self.assertRaises(ValueError):
                list(
                    bootstrap.iter_catalog(
                        bootstrap.validate_input(m, c, h, expected_rows=1)
                    )
                )
            m, c, h = fixture(folder, [row()], rows_count=2)
            with self.assertRaises(ValueError):
                list(
                    bootstrap.iter_catalog(
                        bootstrap.validate_input(m, c, h, expected_rows=2)
                    )
                )
            m, c, h = fixture(folder, [row()])
            c.write_text("malformed")
            with self.assertRaises(ValueError):
                bootstrap.validate_input(m, c, h, expected_rows=1)


if __name__ == "__main__":
    unittest.main()
