"""Explicit streamed public-catalog bootstrap; never run on application startup."""

from __future__ import annotations
import argparse
import asyncio
from datetime import UTC, datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys

PUBLIC_COLUMNS = frozenset(
    (
        "app_id",
        "name",
        "tags",
        "positive",
        "negative",
        "owners_min",
        "avg_playtime_forever",
        "cover_url",
        "hltb_main_hours",
        "hltb_extra_hours",
        "hltb_completionist_hours",
        "embedding",
        "igdb_game_id",
        "igdb_external_game_id",
        "seeded_at",
        "updated_at",
    )
)
BASELINE = "94e5559f1c0a45e275d0f92435c24511aa4da71a"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_input(manifest_path, catalog_path, expected_hash, *, expected_rows=19219):
    manifest_path, catalog_path = Path(manifest_path), Path(catalog_path)
    if not re.fullmatch("[a-f0-9]{64}", expected_hash):
        raise ValueError("manifest_hash_required")
    if (
        manifest_path.name != "manifest.json"
        or catalog_path.name != "catalog.jsonl"
        or ".." in manifest_path.parts
        or ".." in catalog_path.parts
    ):
        raise ValueError("fixed_input_paths_required")
    if manifest_path.parent.resolve() != catalog_path.parent.resolve():
        raise ValueError("one_verified_input_directory_required")
    for path in (manifest_path, catalog_path):
        if not path.is_file() or any(
            p.is_symlink() or p.is_junction() for p in (path, *path.parents)
        ):
            raise ValueError("regular_input_files_required")
    if digest(manifest_path) != expected_hash:
        raise ValueError("manifest_hash_mismatch")
    manifest = json.loads(manifest_path.read_text())
    if (
        manifest.get("status") != "complete"
        or manifest.get("schema_revision") != "0009"
        or manifest.get("source_sha") != BASELINE
    ):
        raise ValueError("unsupported_capture_provenance")
    as_of = datetime.fromisoformat(manifest["as_of"])
    if as_of.utcoffset() is None or as_of > datetime.now(UTC):
        raise ValueError("invalid_capture_time")
    entry = manifest["files"]["catalog.jsonl"]
    if (
        entry["rows"] != expected_rows
        or catalog_path.stat().st_size != entry["bytes"]
        or digest(catalog_path) != entry["sha256"]
    ):
        raise ValueError("catalog_hash_size_count_mismatch")
    return {
        "path": catalog_path,
        "rows": expected_rows,
        "as_of": manifest["as_of"],
        "manifest_sha256": expected_hash,
        "catalog_sha256": entry["sha256"],
    }


def iter_catalog(accepted):
    last = 0
    count = 0
    with accepted["path"].open(encoding="utf-8") as stream:
        for line in stream:
            if len(line) > 65536:
                raise ValueError("catalog_row_too_large")
            row = json.loads(line)
            if set(row) != PUBLIC_COLUMNS:
                raise ValueError("unsupported_catalog_columns")
            app = row["app_id"]
            if type(app) is not int or app <= last:
                raise ValueError("catalog_identity_order")
            last = app
            if not isinstance(row["name"], str) or len(row["name"]) > 4096:
                raise ValueError("catalog_name")
            tags = row["tags"]
            if (
                not isinstance(tags, dict)
                or len(tags) > 1000
                or any(
                    not isinstance(k, str) or type(v) is not int or v < 0
                    for k, v in tags.items()
                )
            ):
                raise ValueError("catalog_tags")
            for key in ("positive", "negative", "owners_min", "avg_playtime_forever"):
                if type(row[key]) is not int or row[key] < 0:
                    raise ValueError("catalog_count")
            for key in (
                "hltb_main_hours",
                "hltb_extra_hours",
                "hltb_completionist_hours",
            ):
                if row[key] is not None and (
                    type(row[key]) not in (float, int)
                    or not math.isfinite(row[key])
                    or row[key] < 0
                ):
                    raise ValueError("catalog_duration")
            embedding = row["embedding"]
            if embedding is not None and (
                not isinstance(embedding, list)
                or len(embedding) != 384
                or any(
                    type(v) not in (int, float) or not math.isfinite(v)
                    for v in embedding
                )
            ):
                raise ValueError("catalog_vector")
            for key in ("seeded_at", "updated_at"):
                stamp = datetime.fromisoformat(row[key])
                if stamp.utcoffset() is None:
                    raise ValueError("catalog_timestamp")
                row[key] = stamp
            # Historical bytes retain UNKNOWN provenance. No source timestamp is refreshed.
            row.update(
                metadata_status="ready" if tags and row["name"].strip() else "minimal",
                canonical_input_hash=None,
                embedding_input_hash=None,
                embedding_encoder_version=None,
            )
            count += 1
            yield row
    if (
        count != accepted["rows"]
        or digest(accepted["path"]) != accepted["catalog_sha256"]
    ):
        raise ValueError("catalog_changed_during_import")


async def import_rows(session, accepted, expected_database):
    from sqlalchemy import text, insert
    from hyperion.catalog.identities import assign_catalog_identities
    from hyperion.models.catalog_game import CatalogGame
    from hyperion.data_versions import bump_catalog_version

    if await session.scalar(text("SELECT current_database()")) != expected_database:
        raise ValueError("explicit_database_identity_mismatch")
    if await session.scalar(
        text("SELECT count(*) FROM catalog_games")
    ) or await session.scalar(text("SELECT count(*) FROM users")):
        raise ValueError("fresh_empty_private_target_required")
    batch = []
    for row in iter_catalog(accepted):
        batch.append(row)
        if len(batch) == 250:
            await session.execute(insert(CatalogGame), batch)
            batch.clear()
    if batch:
        await session.execute(insert(CatalogGame), batch)
    # Imported rows receive permanent Hyperion identities in the same transaction.
    await assign_catalog_identities(session)
    await bump_catalog_version(session)
    if (
        await session.scalar(text("SELECT count(*) FROM catalog_games"))
        != accepted["rows"]
    ):
        raise ValueError("catalog_import_count")


async def run(args):
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import text
    from hyperion.db import dispose_engine, get_sessionmaker

    accepted = validate_input(args.manifest, args.catalog, args.manifest_sha256)
    try:
        async with get_sessionmaker().begin() as session:
            heads = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
            current = set(
                (
                    await session.scalars(
                        text("SELECT version_num FROM alembic_version")
                    )
                ).all()
            )
            if heads != current:
                raise ValueError("current_migration_required")
            await import_rows(session, accepted, args.database)
        # Receipt after commit contains public aggregate/provenance only.
        receipt = {k: str(v) for k, v in accepted.items() if k != "path"}
        receipt.update(
            status="PASS", historical_vectors="unverified", provenance_rebuilt=False
        )
        Path(args.receipt).write_text(json.dumps(receipt, indent=2))
        print(json.dumps(receipt))
    finally:
        await dispose_engine()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except Exception as exc:
        category = str(exc) if re.fullmatch("[a-z_]+", str(exc)) else type(exc).__name__
        sys.exit("catalog_bootstrap: FAILED " + category)


if __name__ == "__main__":
    main()
