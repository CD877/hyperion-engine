"""Chronological dataset and immutable capture validation."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

BASELINE_SHA = "94e5559f1c0a45e275d0f92435c24511aa4da71a"


def read_json(path: Path) -> Any:
    def invalid(value: str) -> None:
        raise ValueError("nonfinite JSON")

    return json.loads(path.read_text(encoding="utf8"), parse_constant=invalid)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf8")


def validate_capture(path: Path) -> dict[str, Any]:
    path = path.resolve(strict=True)
    manifest = read_json(path)
    if (
        not isinstance(manifest, dict)
        or manifest.get("status") != "complete"
        or manifest.get("source_sha") != BASELINE_SHA
        or manifest.get("schema_revision") != "0009"
    ):
        raise ValueError("completed original schema0009 capture required")
    for key in (
        "dataset_version",
        "created_at",
        "baseline_profile_file",
        "profile_snapshot_ids",
        "catalog_version",
        "policy_versions",
        "train_before",
        "validation_before",
        "test_after",
        "title_groups",
        "excluded_feedback_ids",
        "evaluation_consent",
        "scope",
    ):
        if key not in manifest:
            raise ValueError("incomplete dataset manifest")
    clock = datetime.fromisoformat(manifest["as_of"])
    if (
        clock.utcoffset() is None
        or not manifest["evaluation_consent"]
        or not manifest["scope"]
        or manifest["profile_snapshot_ids"] != []
    ):
        raise ValueError("invalid capture scope/clock/snapshot provenance")
    files = manifest.get("files")
    required = {
        "catalog.jsonl",
        "owned_games.json",
        "player_unlocks.json",
        "game_achievement_pcts.json",
        "preferences.json",
        "tag_idf.json",
        "excluded_games.json",
        "recommendation_feedback.json",
        "playtime_snapshots.json",
        manifest["baseline_profile_file"],
        "familiar_only.json",
    }
    required |= {
        f"legacy_{mode}_{suffix}.json"
        for mode in ("similar", "playstyle", "mood")
        for suffix in ("top20", "decision_report")
    }
    if not isinstance(files, dict) or not required <= files.keys():
        raise ValueError("missing capture artifacts")
    values: dict[str, Any] = {}
    for name, entry in files.items():
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or "/" in name
            or "\\" in name
            or name in {".", ".."}
        ):
            raise ValueError("unsafe artifact path")
        artifact = path.parent / name
        if (
            artifact.is_symlink()
            or artifact.resolve().parent != path.parent
            or not artifact.is_file()
        ):
            raise ValueError("unsafe artifact path")
        if artifact.stat().st_size != entry["bytes"] or digest(artifact) != entry["sha256"]:
            raise ValueError("capture artifact integrity failure")
        value = (
            [json.loads(line) for line in artifact.read_text(encoding="utf8").splitlines()]
            if name.endswith(".jsonl")
            else read_json(artifact)
        )
        count = len(value) if isinstance(value, list) else 1
        if count != entry["rows"]:
            raise ValueError("capture row count mismatch")
        values[name] = value
    if manifest["catalog_version"] != files["catalog.jsonl"]["sha256"]:
        raise ValueError("catalog identity mismatch")
    ids = [r["app_id"] for r in values["catalog.jsonl"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate catalog identities")
    return {"manifest": manifest, "manifest_sha256": digest(path), "artifacts": values}


@dataclass(frozen=True)
class SplitEvent:
    event_id: str
    run_id: str
    app_id: int
    occurred_at: datetime


def split_events[T: SplitEvent](
    events: list[T], train_before: datetime, validation_before: datetime
) -> tuple[tuple[T, ...], tuple[T, ...], tuple[T, ...]]:
    if (
        train_before.utcoffset() is None
        or validation_before.utcoffset() is None
        or train_before >= validation_before
    ):
        raise ValueError("ordered aware split boundaries required")
    splits: list[list[T]] = [[], [], []]
    ids: set[str] = set()
    items: dict[tuple[str, int], int] = {}
    for event in sorted(events, key=lambda e: (e.occurred_at, e.event_id)):
        if event.occurred_at.utcoffset() is None:
            raise ValueError("aware event timestamp required")
        if event.event_id in ids:
            raise ValueError("duplicate event")
        ids.add(event.event_id)
        index = (
            0
            if event.occurred_at < train_before
            else 1
            if event.occurred_at < validation_before
            else 2
        )
        item = (event.run_id, event.app_id)
        if item in items and items[item] != index:
            raise ValueError("same run item crosses splits")
        items[item] = index
        splits[index].append(event)
    return tuple(splits[0]), tuple(splits[1]), tuple(splits[2])
