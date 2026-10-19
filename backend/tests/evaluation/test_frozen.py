import json
from dataclasses import replace

import pytest
from tests.recommender.test_channels import IDENTITY, V1, feature, inputs, request, source

from hyperion.evaluation.adapters import FrozenRepository, build_frozen_inputs
from hyperion.evaluation.dataset import validate_capture
from hyperion.recommender.channels import RetrievalQuery
from hyperion.recommender.run_adapter import generate_ranked_run_from_repository


def test_capture_refuses_hash_corruption_and_traversal(capture):
    valid = validate_capture(capture)
    assert valid["manifest"]["schema_revision"] == "0009"
    path = capture.parent / "owned_games.json"
    path.write_text("[]", encoding="utf8")
    with pytest.raises(ValueError, match="integrity"):
        validate_capture(capture)
    manifest = json.loads(capture.read_text())
    manifest["files"]["../outside"] = manifest["files"].pop("owned_games.json")
    capture.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="artifact path|missing capture"):
        validate_capture(capture)


def test_pure_r1_construction_preserves_gap_and_unknown_provenance(capture):
    frozen = build_frozen_inputs(validate_capture(capture))
    assert len(frozen.features) == 3
    assert frozen.ranking.current_owned_app_ids == frozenset({1, 4})
    assert frozen.ranking.library_synced_at is None
    assert frozen.ranking.profile_snapshot.profile.profile_schema_version == "evidence-v1"
    assert {s.app_id for s in frozen.ranking.profile_snapshot.source_contributions} == {1}
    assert frozen.coverage["owned_titles"] == 2
    assert frozen.coverage["catalog_owned_titles"] == 1
    assert frozen.coverage["catalog_playtime_fraction"] == pytest.approx(2 / 3)


async def test_repository_filters_before_limit_and_uses_real_cosine_backlog_order():
    a, b, c = (
        feature(1, vector=(0.8, 0.6) + (0.0,) * 382),
        feature(2, vector=(10.0, 0.0) + (0.0,) * 382),
        feature(3, vector=V1),
    )
    data = inputs((source(a),), membership=frozenset({1, 2, 3}))
    repo = FrozenRepository(
        (a, b, c),
        data,
        request(scope="library"),
        ((1, 30), (2, 5), (3, 10)),
        expected_encoder_version=IDENTITY,
    )
    assert [
        f.app_id for f in await repo.fetch(RetrievalQuery("familiar", "vector", 2, vector=V1))
    ] == [2, 3]
    assert [f.app_id for f in await repo.fetch(RetrievalQuery("backlog", "backlog", 3))] == [
        2,
        3,
        1,
    ]
    restricted = FrozenRepository(
        (a, b, c),
        replace(data, current_owned_app_ids=frozenset({3})),
        request(scope="library"),
        (),
        expected_encoder_version=IDENTITY,
    )
    assert [
        f.app_id
        for f in await restricted.fetch(RetrievalQuery("interest", "attributes", 1, tags=("rpg",)))
    ] == [3]


async def test_real_offline_generator_uses_all_catalog_inputs_and_serialized_issue_stays_immutable(
    capture,
):
    from pydantic import TypeAdapter

    from hyperion.recommender.contracts import GeneratedRun

    frozen = build_frozen_inputs(validate_capture(capture))
    repo = FrozenRepository(
        frozen.features,
        frozen.ranking,
        request(scope="discovery"),
        frozen.playtime,
        expected_encoder_version=None,
    )
    generated = await generate_ranked_run_from_repository(
        repo, 101, request(scope="discovery"), frozen.ranking, expected_encoder_version=None
    )
    assert generated.items and all(i.app_id in {2, 99} for i in generated.items)
    from hyperion.recommender.version import EVIDENCE_POLICY_VERSION

    assert generated.policy_version == EVIDENCE_POLICY_VERSION
    payload = TypeAdapter(GeneratedRun).dump_json(generated)
    changed = replace(
        frozen.ranking,
        preferences=replace(frozen.ranking.preferences, facet_weights={"jrpg": 0.25}),
    )
    await generate_ranked_run_from_repository(
        FrozenRepository(
            frozen.features,
            changed,
            request(scope="discovery"),
            frozen.playtime,
            expected_encoder_version=None,
        ),
        101,
        request(scope="discovery"),
        changed,
        expected_encoder_version=None,
    )
    assert TypeAdapter(GeneratedRun).dump_json(generated) == payload
