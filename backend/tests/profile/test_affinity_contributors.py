"""Exact vector membership is distinct from the retained observation membership."""

from dataclasses import replace

import pytest
from pydantic import TypeAdapter

from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.affinity import project_affinity
from hyperion.profile.contracts import ProfileSourceContribution
from hyperion.profile.embedding import compute_taste_embedding
from hyperion.profile.evidence import TasteAnchor

V1 = (1.0, 0.0) + (0.0,) * 382
V2 = (0.0, 1.0) + (0.0,) * 382
ENCODER = "synthetic-contributor-encoder"


def public(app, vector=None):
    encoded = make_encoder_input(str(app), ("Shared",))
    return CatalogFeatureData(
        app,
        str(app),
        (("Shared", 1),),
        (),
        100,
        0.8,
        None,
        vector,
        encoded.input_hash,
        encoded.input_hash if vector else None,
        ENCODER if vector else None,
        encoded,
    )


def test_every_anchor_uses_exact_verified_positive_weight_centroid_members():
    features = [
        public(1, V1),
        public(2),
        replace(public(3, V2), embedding_encoder_version="other"),
        public(4, V2),
        public(5, V1),
        public(6, V1),
    ]
    weights = ((2.0, 3.0), (9.0, 4.0), (5.0, 6.0), (4.0, 0.0), (0.0, 10.0), (7.0, 2.0))
    sources = tuple(
        ProfileSourceContribution(f.app_id, base, (("Shared", base),), (), f.feature_hash, recent)
        for f, (base, recent) in zip(features, weights, strict=True)
    )
    current = project_affinity(
        sources,
        {f.feature_hash: f for f in features},
        game_states={6: UserGameState(6, enjoyment="not_for_me")},
        preferences=PreferencesOut(),
        expected_encoder_version=ENCODER,
    )
    anchors = {a.source: a for a in current.anchors}
    assert anchors["lifetime"].app_ids == (1, 2, 3, 4)
    assert anchors["lifetime"].evidence_ids == ("play:1", "play:2", "play:3", "play:4")
    assert anchors["lifetime"].vector_app_ids == (1, 4)
    assert anchors["interest"].vector_app_ids == (1, 4)
    assert anchors["recent"].app_ids == (1, 2, 3)
    assert anchors["recent"].vector_app_ids == (1,)
    assert anchors["lifetime"].embedding == tuple(compute_taste_embedding([(V1, 2.0), (V2, 4.0)]))
    assert anchors["recent"].embedding == V1
    unverified = project_affinity(
        sources,
        {f.feature_hash: f for f in features},
        game_states={},
        preferences=PreferencesOut(),
        expected_encoder_version=None,
    )
    assert all(a.vector_app_ids == () and a.embedding == () for a in unverified.anchors)


def test_old_anchor_payload_defaults_to_unknown_vector_membership_and_new_membership_is_immutable():
    old = {
        "app_ids": [1, 2],
        "embedding": list(V1),
        "tags": ["Shared"],
        "source": "lifetime",
        "evidence_ids": ["play:1", "play:2"],
    }
    adapter = TypeAdapter(TasteAnchor)
    restored = adapter.validate_python(old)
    assert restored.vector_app_ids == ()
    members = [1]
    current = TasteAnchor((1, 2), V1, ("Shared",), "lifetime", ("play:1", "play:2"), members)
    members.append(2)
    assert current.vector_app_ids == (1,)
    assert adapter.validate_json(adapter.dump_json(current)) == current
    with pytest.raises(AttributeError):
        current.vector_app_ids += (2,)
