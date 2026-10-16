import json
import socket
from dataclasses import replace

import pytest
from pydantic import TypeAdapter

from hyperion.evaluation.adapters import FrozenInputs
from hyperion.evaluation.runner import freeze_capture, load_frozen, run_comparison


async def test_offline_freeze_run_preserves_source_and_uses_canonical_interventions(
    capture, monkeypatch
):
    def deny(*args, **kwargs):
        raise AssertionError("network forbidden")

    monkeypatch.setattr(socket.socket, "connect", deny)
    before = capture.read_bytes()
    frozen_path = capture.parent / "frozen-v1"
    freeze_capture(capture, frozen_path)
    frozen = load_frozen(frozen_path)
    assert len(frozen.features) == 3
    report = await run_comparison(
        frozen_path, capture.parent / "comparison-v1", ("legacy", "familiar-only", "evidence-v1")
    )
    assert report["catalog_count"] == 3
    assert report["precision_at10"] is None and report["ndcg_at10"] is None
    assert len(report["arms"]) == 45
    assert all(
        r["audit"]["state_scope_violations"] == 0 and r["audit"]["lineage_violations"] == 0
        for r in report["arms"]
    )
    assert report["acted_outcomes"] == "unassessed"
    assert capture.read_bytes() == before
    # Both frozen typed values and their hashes reject mutation/corruption.
    with pytest.raises(TypeError):
        frozen.ranking.preferences.facet_weights["jrpg"] = 4
    path = frozen_path / "dataset.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="integrity"):
        load_frozen(frozen_path)


def test_freeze_refuses_outside_dated_directory_and_future_feedback(capture, tmp_path):
    with pytest.raises(ValueError, match="derived"):
        freeze_capture(capture, tmp_path / "outside")
    from hyperion.evaluation.dataset import digest

    path = capture.parent / "recommendation_feedback.json"
    path.write_text(json.dumps([{"created_at": "2026-10-16T00:00:00+00:00"}]), encoding="utf8")
    manifest = json.loads(capture.read_text())
    manifest["files"][path.name] = {"sha256": digest(path), "bytes": path.stat().st_size, "rows": 1}
    capture.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="future feedback"):
        freeze_capture(capture, capture.parent / "frozen-v1")


def test_frozen_serialization_does_not_consume_legacy_profile(capture):
    freeze_capture(capture, capture.parent / "frozen-v1")
    frozen = load_frozen(capture.parent / "frozen-v1")
    restored = TypeAdapter(FrozenInputs).validate_json(TypeAdapter(FrozenInputs).dump_json(frozen))
    assert restored == frozen
    assert (
        replace(frozen.ranking, feedback_revision=999).profile_snapshot
        == frozen.ranking.profile_snapshot
    )
