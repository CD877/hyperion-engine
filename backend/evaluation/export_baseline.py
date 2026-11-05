"""Freeze schema0009 inputs and untouched legacy outputs, without provider access.

Run from the original backend, with DSN and subject in named environment variables.
This module deliberately does not import future evaluation/persistence contracts.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from pathlib import Path

from sqlalchemy import event, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

SOURCE_SHA = "94e5559f1c0a45e275d0f92435c24511aa4da71a"
SUBJECT_ALIAS = "subject-1"
PAGE_SIZE = 1000
MODES = ("similar", "playstyle", "mood")
# Explicit schema0009 projections. No arbitrary table, column or SQL CLI arguments.
PROJECTIONS = {
    "catalog_games": (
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
    ),
    "owned_games": (
        "app_id",
        "playtime_forever",
        "playtime_windows_forever",
        "playtime_mac_forever",
        "playtime_linux_forever",
        "playtime_deck_forever",
        "playtime_2weeks",
        "rtime_last_played",
        "updated_at",
    ),
    "player_unlocks": (
        "source",
        "source_game_key",
        "api_name",
        "igdb_game_id",
        "achieved",
        "unlock_time",
        "updated_at",
    ),
    "playtime_snapshots": (
        "id",
        "app_id",
        "snapshot_at",
        "playtime_forever",
        "playtime_2weeks",
        "rtime_last_played",
    ),
    "excluded_games": ("app_id", "platform", "created_at"),
    "recommendation_feedback": (
        "id",
        "app_id",
        "igdb_game_id",
        "mode",
        "rank",
        "score",
        "verdict",
        "shown_reason",
        "user_action",
        "feedback_reason",
        "created_at",
    ),
    "platform_identities": ("platform", "created_at", "updated_at"),
    "game_achievement_pcts": ("app_id", "api_name", "percent", "updated_at"),
}
SUBJECT_COLUMNS = {
    "owned_games": "steam_id",
    "player_unlocks": "steam_id",
    "playtime_snapshots": "steam_id",
    "excluded_games": "steam_id",
    "recommendation_feedback": "user_steam_id",
    "platform_identities": "user_steam_id",
}
ORDER_BY = {
    "owned_games": "app_id",
    "player_unlocks": "source, source_game_key, api_name",
    "playtime_snapshots": "id",
    "excluded_games": "app_id",
    "recommendation_feedback": "id",
    "platform_identities": "platform",
    "game_achievement_pcts": "app_id, api_name",
}
ALLOWED_TABLES = frozenset(PROJECTIONS) | {"alembic_version"}


def private_value(value, subject):
    """Serialize dataclasses/vectors, replacing account keys with a private alias."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        value = dataclasses.asdict(value)
    if isinstance(value, dict):
        return {
            ("subject" if str(key) in {"steam_id", "user_steam_id"} else str(key)): (
                SUBJECT_ALIAS
                if str(key) in {"steam_id", "user_steam_id"}
                else private_value(item, subject)
            )
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [private_value(item, subject) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "tolist"):
        return private_value(value.tolist(), subject)
    if isinstance(value, str):
        return re.sub(rf"(?<![A-Za-z0-9]){subject}(?![A-Za-z0-9])", SUBJECT_ALIAS, value)
    return value


def coverage(owned, embedded_ids, catalog_ids):
    count = len(owned)
    minutes = sum(row["playtime_forever"] for row in owned)
    catalog_count = sum(row["app_id"] in catalog_ids for row in owned)
    embedded_count = sum(row["app_id"] in embedded_ids for row in owned)
    catalog_minutes = sum(row["playtime_forever"] for row in owned if row["app_id"] in catalog_ids)
    embedded_minutes = sum(
        row["playtime_forever"] for row in owned if row["app_id"] in embedded_ids
    )
    return {
        "owned_titles": count,
        "owned_playtime_minutes": minutes,
        "catalog_owned_titles": catalog_count,
        "embedded_owned_titles": embedded_count,
        "missing_owned_catalog": count - catalog_count,
        "missing_owned_embedding": count - embedded_count,
        "catalog_title_fraction": catalog_count / count if count else None,
        "embedding_title_fraction": embedded_count / count if count else None,
        "catalog_playtime_fraction": catalog_minutes / minutes if minutes else None,
        "embedding_playtime_fraction": embedded_minutes / minutes if minutes else None,
        "unknown_support_policy": "missing is unknown; zero denominator is null",
    }


class ArtifactWriter:
    """Exclusive destination; completed manifest is published only after all data."""

    def __init__(self, directory, subject):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        if any(self.directory.iterdir()):
            raise RuntimeError("Baseline destination must be empty")
        self.subject = subject
        self.files = {}

    def _record(self, name, rows):
        path = self.directory / name
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        self.files[name] = {
            "sha256": digest,
            "bytes": path.stat().st_size,
            "rows": rows,
        }

    def json(self, name, value):
        data = (
            json.dumps(
                private_value(value, self.subject),
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                indent=2,
            )
            + "\n"
        )
        (self.directory / name).write_text(data, encoding="utf-8", newline="\n")
        self._record(name, len(value) if isinstance(value, (list, tuple)) else 1)

    def complete(self, metadata):
        manifest = private_value({**metadata, "files": self.files}, self.subject)
        temporary = self.directory / "manifest.partial"
        temporary.write_text(
            json.dumps(manifest, sort_keys=True, allow_nan=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        temporary.replace(self.directory / "manifest.json")
        return manifest


@asynccontextmanager
async def readonly_snapshot(engine):
    """Use one connection and one repeatable-read, read-only transaction."""
    async with engine.connect() as connection, connection.begin():
        await connection.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        revision = list(
            (await connection.execute(text("SELECT version_num FROM alembic_version"))).scalars()
        )
        if revision != ["0009"]:
            raise RuntimeError("Baseline requires untouched schema0009")
        if await connection.scalar(text("SHOW transaction_read_only")) != "on":
            raise RuntimeError("Read-only transaction required")
        if await connection.scalar(text("SHOW transaction_isolation")) != "repeatable read":
            raise RuntimeError("Repeatable-read transaction required")
        yield connection


def restrict_private_directory(directory):
    """Set and verify private access before any real history is written."""
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if directory.is_symlink():
        raise RuntimeError("Private destination cannot be a link")
    if os.name == "nt":
        # Environment passing avoids treating a path as PowerShell code.
        script = (
            "$ErrorActionPreference='Stop';$p=$env:HYPERION_BASELINE_ACL_PATH;"
            "$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User;"
            "$acl=[IO.Directory]::GetAccessControl($p);"
            "$acl.SetAccessRuleProtection($true,$false);"
            "foreach($r in @($acl.Access)){$acl.RemoveAccessRuleSpecific($r)};"
            "foreach($s in @($sid.Value,'S-1-5-18')){"
            "$id=New-Object Security.Principal.SecurityIdentifier($s);"
            "$r=New-Object Security.AccessControl.FileSystemAccessRule("
            "$id,'FullControl','ContainerInherit,ObjectInherit','None','Allow');"
            "$acl.AddAccessRule($r)};"
            "[IO.Directory]::SetAccessControl($p,$acl);"
            "$check=[IO.Directory]::GetAccessControl($p);"
            "if(-not $check.AreAccessRulesProtected){exit 4};"
            "foreach($r in $check.Access){"
            "$v=$r.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value;"
            "if($v -notin @($sid.Value,'S-1-5-18')){exit 5}}"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "HYPERION_BASELINE_ACL_PATH": str(directory)},
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("Private directory ACL verification failed")
        return {"verified": True, "policy": "protected DACL: current account and SYSTEM"}
    directory.chmod(0o700)
    if directory.stat().st_mode & 0o077:
        raise RuntimeError("Private directory permissions verification failed")
    return {"verified": True, "policy": "owner-only directory mode 0700"}


def git_value(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args],
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        stderr=subprocess.DEVNULL,
    ).strip()


def verify_source(source_root):
    source_root = Path(source_root).resolve()
    # A docs/test-only HEAD is allowed, any legacy product drift is not.
    if git_value(source_root, "diff", SOURCE_SHA, "--", "backend/src/hyperion"):
        raise RuntimeError("Legacy source differs from the original product baseline")
    if git_value(source_root, "status", "--porcelain", "--", "backend/src/hyperion"):
        raise RuntimeError("Legacy product source has uncommitted changes")
    return git_value(source_root, "rev-parse", "HEAD")


async def export_tables(connection, writer, subject):
    catalog_ids, embedded_ids = set(), set()
    count = 0
    last_id = -1
    path = writer.directory / "catalog.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        while True:
            columns = ", ".join(
                "embedding::text AS embedding" if column == "embedding" else column
                for column in PROJECTIONS["catalog_games"]
            )
            rows = (
                (
                    await connection.execute(
                        text(
                            f"SELECT {columns} FROM catalog_games "
                            "WHERE app_id > :last_id ORDER BY app_id LIMIT :page_size"
                        ),
                        {"last_id": last_id, "page_size": PAGE_SIZE},
                    )
                )
                .mappings()
                .all()
            )
            if not rows:
                break
            for raw in rows:
                row = dict(raw)
                if row["embedding"] is not None:
                    row["embedding"] = json.loads(row["embedding"])
                    embedded_ids.add(row["app_id"])
                catalog_ids.add(row["app_id"])
                handle.write(
                    json.dumps(
                        private_value(row, subject),
                        sort_keys=True,
                        allow_nan=False,
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            count += len(rows)
            last_id = rows[-1]["app_id"]
    writer._record("catalog.jsonl", count)
    exported = {}
    for table, columns in PROJECTIONS.items():
        if table == "catalog_games":
            continue
        if table == "game_achievement_pcts":
            where = (
                "app_id IN (SELECT app_id FROM owned_games WHERE steam_id = :subject) OR "
                "app_id::text IN (SELECT source_game_key FROM player_unlocks "
                "WHERE steam_id = :subject AND source = 'steam')"
            )
        else:
            where = f"{SUBJECT_COLUMNS[table]} = :subject"
        rows = (
            (
                await connection.execute(
                    text(
                        f"SELECT {', '.join(columns)} FROM {table} "
                        f"WHERE {where} ORDER BY {ORDER_BY[table]}"
                    ),
                    {"subject": subject},
                )
            )
            .mappings()
            .all()
        )
        exported[table] = [
            {**dict(row), **({"subject": SUBJECT_ALIAS} if table in SUBJECT_COLUMNS else {})}
            for row in rows
        ]
        writer.json(f"{table}.json", exported[table])
        writer.files[f"{table}.json"]["rows"] = len(rows)
    writer.json("coverage.json", coverage(exported["owned_games"], embedded_ids, catalog_ids))
    return exported


def scored_input(scored):
    return {
        "app_id": scored.game.app_id,
        "raw_score": scored.raw_score,
        "reasons": scored.reasons,
        "explanation": scored.explanation.to_dict() if scored.explanation else None,
        "catalog_input_ref": "catalog.jsonl",
    }


async def capture_legacy(session, writer, subject, as_of):
    from hyperion.decision import service
    from hyperion.decision.preferences import get_preferences
    from hyperion.models.catalog_game import CatalogGame
    from hyperion.models.excluded_game import ExcludedGame
    from hyperion.models.owned_game import OwnedGame
    from hyperion.profile import builder
    from hyperion.recommender import engine, scorers, tag_idf

    previous_idf = tag_idf._cache
    tag_idf.reset_cache()
    originals = []
    profiles = []
    observations = {}
    phase = "profile"

    def observe(owner, name, replacement):
        original = getattr(owner, name)
        originals.append((owner, name, original))
        setattr(owner, name, replacement)
        return original

    original_builder = builder.build_profile

    async def observed_profile(*args, **kwargs):
        profile = await original_builder(*args, **kwargs)
        profiles.append({"phase": phase, "profile": dataclasses.asdict(profile)})
        return profile

    observe(builder, "build_profile", observed_profile)
    observe(service, "build_profile", observed_profile)
    decision_pool_states = {}
    original_owned_pool = service._fetch_owned_pool

    async def observed_owned_pool(*args, **kwargs):
        games, abandoned = await original_owned_pool(*args, **kwargs)
        decision_pool_states[phase] = {
            "owned_candidate_ids": [game.app_id for game in games],
            "abandoned_ids": sorted(abandoned),
        }
        return games, abandoned

    observe(service, "_fetch_owned_pool", observed_owned_pool)

    def observed_score(original):
        def score(instance, candidates, **kwargs):
            result = original(instance, candidates, **kwargs)
            # Copy before the original caller normalizes scores/preferences in place.
            observations.setdefault(phase, []).append(
                {
                    "scorer": type(instance).__name__,
                    "candidate_ids": [game.app_id for game in candidates],
                    "catalog_input_ref": "catalog.jsonl",
                    "inputs": private_value(kwargs, subject),
                    "scorer_state": private_value(vars(instance), subject),
                    "scores_before_preferences_and_normalization": [
                        scored_input(item) for item in result
                    ],
                }
            )
            return result

        return score

    for scorer in (scorers.SimilarScorer, scorers.PlaystyleScorer, scorers.MoodScorer):
        observe(scorer, "score", observed_score(scorer.score))
    try:
        writer.json("tag_idf.json", await tag_idf.get_tag_idf(session))
        profile = await builder.build_profile(session, subject)
        writer.json("baseline_profile.json", profile)
        writer.json(
            "preferences.json",
            {
                "version": "hardcoded-schema0009-" + SOURCE_SHA,
                "origin": "backend/src/hyperion/decision/preferences.py",
                "declaration": "manual Stage A facet multipliers; not inferred feedback",
                "preferences": get_preferences(subject),
            },
        )
        for mode in MODES:
            phase = "recommendation/" + mode
            writer.json(
                f"legacy_{mode}_top20.json",
                await engine.run_recommendation(
                    session,
                    subject,
                    mode,
                    limit=20,
                    now=as_of,
                ),
            )
            phase = "decision/" + mode
            sections, items, notes, source_mode = await service.build_decision_report(
                session,
                subject,
                mode=mode,
                limit_per_section=20,
                now=as_of,
            )
            writer.json(
                f"legacy_{mode}_decision_report.json",
                {
                    "sections": sections,
                    "items": items,
                    "notes": notes,
                    "source_mode": source_mode,
                },
            )
        writer.json(
            "legacy_channel_inputs.json",
            {
                "profile_ref": "baseline_profile.json",
                "idf_ref": "tag_idf.json",
                "preferences_ref": "preferences.json",
                "channels": observations,
                "decision_pool_states": decision_pool_states,
            },
        )
        # Full snapshot universe; this simple comparator has no MMR/trait/preference terms.
        owned_ids = set(
            (
                await session.scalars(select(OwnedGame.app_id).where(OwnedGame.steam_id == subject))
            ).all()
        )
        excluded = set(
            (
                await session.scalars(
                    select(ExcludedGame.app_id).where(ExcludedGame.steam_id == subject)
                )
            ).all()
        )
        familiar = []
        if profile.taste_embedding:
            games = (
                await session.scalars(
                    select(CatalogGame)
                    .where(
                        CatalogGame.embedding.is_not(None),
                        CatalogGame.positive + CatalogGame.negative >= 50,
                    )
                    .order_by(CatalogGame.app_id)
                )
            ).all()
            for game in games:
                if game.app_id not in owned_ids | excluded:
                    familiar.append(
                        {
                            "app_id": game.app_id,
                            "score": scorers._cosine(list(game.embedding), profile.taste_embedding),
                        }
                    )
        familiar.sort(key=lambda row: (-row["score"], row["app_id"]))
        writer.json(
            "familiar_only.json",
            {
                "policy": "centroid cosine; unowned/not excluded; >=50 reviews; app_id ties",
                "eligible_count": len(familiar),
                "all_candidates": familiar,
                "top20": familiar[:20],
            },
        )
        writer.json("profile_observations.json", profiles)
    finally:
        for owner, name, original in reversed(originals):
            setattr(owner, name, original)
        tag_idf._cache = previous_idf


async def export_baseline(dsn, subject, output, *, source_root, access=None):
    if not 1 <= subject < 2**63:
        raise RuntimeError("A positive 64-bit subject is required")
    source_head = verify_source(source_root)
    # Import the original package only; never a later integration checkout.
    src = str(Path(source_root).resolve() / "backend" / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    import hyperion

    if Path(hyperion.__file__).resolve().parent != Path(src) / "hyperion":
        raise RuntimeError("Imported legacy package is outside selected source checkout")
    writer = ArtifactWriter(output, subject)
    engine = create_async_engine(dsn, echo=False, hide_parameters=True)

    # Defense in depth: prevent application SELECTs from unrelated tables.
    def guard(_conn, _cursor, statement, _parameters, _context, _executemany):
        normalized = statement.strip().lower()
        if normalized.startswith(("show ", "set transaction ")):
            return
        if not normalized.startswith("select ") or ";" in normalized.rstrip(";"):
            raise RuntimeError("Baseline allows fixed SELECTs only")
        tables = set(re.findall(r"\b(?:from|join)\s+([a-z_][a-z_0-9]*)", normalized))
        if not tables <= ALLOWED_TABLES:
            raise RuntimeError("Baseline SELECT references a table outside the allowlist")

    event.listen(engine.sync_engine, "before_cursor_execute", guard)
    previous_logging = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        async with readonly_snapshot(engine) as connection:
            as_of = await connection.scalar(text("SELECT transaction_timestamp()"))
            started = datetime.now(UTC)
            await export_tables(connection, writer, subject)
            async with AsyncSession(
                bind=connection, autoflush=False, expire_on_commit=False
            ) as session:
                await capture_legacy(session, writer, subject, as_of)
            ended = datetime.now(UTC)
        # A rolled-back/failed transaction never publishes a completed manifest.
        exporter_root = Path(__file__).resolve().parents[2]
        metadata = {
            "dataset_version": "schema0009-baseline-v1",
            "status": "complete",
            "created_at": datetime.now(UTC),
            "as_of": as_of,
            "schema_revision": "0009",
            "source_sha": SOURCE_SHA,
            "source_checkout_head": source_head,
            "exporter_sha": git_value(exporter_root, "rev-parse", "HEAD"),
            "exporter_file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "baseline_profile_file": "baseline_profile.json",
            "profile_snapshot_ids": [],
            "catalog_version": writer.files["catalog.jsonl"]["sha256"],
            "source_columns": PROJECTIONS,
            "policy_versions": {
                "legacy": SOURCE_SHA,
                "familiar-only": "centroid-cosine-v1",
                "preferences": "hardcoded-schema0009-" + SOURCE_SHA,
            },
            "algorithm_config": {
                "recommendation_pool": 200,
                "decision_unowned_pool": 100,
                "decision_owned_pool": 100,
                "mmr_lambda": 0.7,
                "mmr_pool": 20,
                "profile_top_played_count": 10,
                "profile_weighting": "raw minutes",
                "mode_now": as_of,
                "legacy_unpinned_clock_window": [started, ended],
                "profile_clock_source": (
                    "profile_observations.json computed_at; original datetime.now"
                ),
            },
            "train_before": None,
            "validation_before": None,
            "test_after": None,
            "title_groups": [],
            "excluded_feedback_ids": [],
            "evaluation_consent": "existing authorized private baseline capture only",
            "scope": "one aliased subject; no external provider calls; no human efficacy claim",
            "private_access": access or {"verified": False, "scope": "disposable test"},
            "expires_at": (as_of + timedelta(days=90)),
            "deletion_inventory": "this dated local baseline directory and derived artifacts",
            "transaction": {"isolation": "repeatable read", "read_only": True},
            "omitted_fields": {
                "platform_identities": [
                    "external_id",
                    "auth_payload_encrypted",
                    "token_expires_at",
                ],
                "excluded_games": ["notes"],
                "recommendation_feedback": ["feedback_note"],
                "reason": "unneeded free text/account credentials are outside replay scope",
            },
        }
        return writer.complete(metadata)
    finally:
        logging.disable(previous_logging)
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-dsn-env", required=True)
    parser.add_argument("--subject-env", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=Path.cwd().parent)
    args = parser.parse_args()
    try:
        output = args.out.resolve()
        expected = args.source_root.resolve() / "backend/evaluation/local/2026-10-15"
        if output != expected:
            raise RuntimeError("Live baseline must use the selected dated private directory")
        git_value(
            args.source_root, "check-ignore", "backend/evaluation/local/2026-10-15/manifest.json"
        )
        access = restrict_private_directory(output)
        result = asyncio.run(
            export_baseline(
                os.environ[args.read_dsn_env],
                int(os.environ[args.subject_env]),
                output,
                source_root=args.source_root,
                access=access,
            )
        )
        manifest_hash = hashlib.sha256((output / "manifest.json").read_bytes()).hexdigest()
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "manifest_sha256": manifest_hash,
                    "catalog_rows": result["files"]["catalog.jsonl"]["rows"],
                    "owned_rows": result["files"]["owned_games.json"]["rows"],
                }
            )
        )
    except Exception as error:
        # Driver/config exceptions can contain DSNs, IDs or SQL parameters.
        print(
            f"Baseline capture failed ({type(error).__name__}); capture not completed.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
