import hashlib
import json
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 10, 15, tzinfo=UTC)


@pytest.fixture
def capture(tmp_path):
    root = tmp_path / "2026-10-15"
    root.mkdir()
    rows = [
        dict(
            app_id=i,
            name=f"Synthetic {i}",
            tags={"JRPG": 2},
            positive=100,
            negative=0,
            embedding=None,
        )
        for i in (1, 2, 99)
    ]
    values = {
        "catalog.jsonl": rows,
        "owned_games.json": [
            dict(
                subject="subject-1",
                app_id=1,
                playtime_forever=120,
                playtime_2weeks=None,
                updated_at=NOW.isoformat(),
            ),
            dict(subject="subject-1", app_id=4, playtime_forever=60, updated_at=NOW.isoformat()),
        ],
        "player_unlocks.json": [],
        "game_achievement_pcts.json": [],
        "playtime_snapshots.json": [],
        "excluded_games.json": [],
        "recommendation_feedback.json": [],
        "preferences.json": {
            "preferences": {"facet_weights": {"jrpg": 2}},
            "version": "synthetic",
            "origin": "synthetic",
        },
        "tag_idf.json": {"JRPG": 1},
        "baseline_profile.json": {},
        "familiar_only.json": {
            "all_candidates": [{"app_id": 2, "score": 0.5}],
            "top20": [{"app_id": 2, "score": 0.5}],
        },
    }
    for mode in ("similar", "playstyle", "mood"):
        values[f"legacy_{mode}_top20.json"] = [{"app_id": 2}]
        values[f"legacy_{mode}_decision_report.json"] = {
            "items": [],
            "sections": [],
            "source_mode": mode,
        }
    files = {}
    for name, value in values.items():
        text = (
            "".join(json.dumps(r) + "\n" for r in value)
            if name.endswith("jsonl")
            else json.dumps(value)
        )
        (root / name).write_text(text, encoding="utf8", newline="\n")
        files[name] = {
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "bytes": len(text.encode()),
            "rows": len(value) if isinstance(value, list) else 1,
        }
    manifest = dict(
        dataset_version="schema0009-baseline-v1",
        status="complete",
        source_sha="94e5559f1c0a45e275d0f92435c24511aa4da71a",
        schema_revision="0009",
        as_of=NOW.isoformat(),
        created_at=NOW.isoformat(),
        baseline_profile_file="baseline_profile.json",
        profile_snapshot_ids=[],
        catalog_version=files["catalog.jsonl"]["sha256"],
        files=files,
        policy_versions={"legacy": "94e5559f1c0a45e275d0f92435c24511aa4da71a"},
        train_before=None,
        validation_before=None,
        test_after=None,
        title_groups=[],
        excluded_feedback_ids=[],
        evaluation_consent="synthetic fixture",
        scope="synthetic only",
    )
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    return root / "manifest.json"
