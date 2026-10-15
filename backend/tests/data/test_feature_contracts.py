"""Canonical public feature identity and verified embedding provenance."""

import hashlib
from dataclasses import replace
from datetime import UTC, datetime

import pytest


def feature():
    from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input

    encoded = make_encoder_input("Example", ["RPG", "Action"])
    return CatalogFeatureData(
        app_id=10,
        name="Example",
        tags=(("RPG", 5), ("Action", 2)),
        facets=("jrpg",),
        reviews=100,
        positive_ratio=0.9,
        hltb_main_hours=None,
        embedding=(0.1,) * 384,
        canonical_input_hash=encoded.input_hash,
        embedding_input_hash=encoded.input_hash,
        embedding_encoder_version="test-encoder-v1",
        encoder_input=encoded,
    )


def test_embedding_hash_represents_exact_sorted_encoded_text():
    from hyperion.catalog.feature_contracts import make_encoder_input

    encoded = make_encoder_input(" Example ", ["RPG", "Action"])
    assert encoded.text == "Example Action RPG"
    assert encoded.input_hash == hashlib.sha256(b"Example Action RPG").hexdigest()
    assert make_encoder_input("Example", ["Action", "RPG"]) == encoded


def test_feature_hash_covers_public_fields_and_is_order_independent():
    original = feature()
    assert (
        replace(original, tags=tuple(reversed(original.tags))).feature_hash == original.feature_hash
    )
    for changed in [
        replace(original, name="Changed"),
        replace(original, reviews=101),
        replace(original, embedding_encoder_version="other"),
        replace(original, embedding=(0.2,) * 384),
        replace(original, facets=("action_rpg",)),
    ]:
        assert changed.feature_hash != original.feature_hash
    assert "base_weight" not in original.canonical_json
    assert "steam_id" not in original.canonical_json


def test_only_matching_provenance_is_vector_eligible():
    from hyperion.catalog.feature_contracts import is_embedding_verified

    original = feature()
    assert is_embedding_verified(original, expected_encoder_version="test-encoder-v1")
    for changed in [
        replace(original, embedding_input_hash=None),
        replace(original, canonical_input_hash=None),
        replace(original, encoder_input=None),
        replace(original, name="New name"),
        replace(original, tags=(("Strategy", 5),)),
        replace(original, embedding_encoder_version="old"),
    ]:
        assert not is_embedding_verified(changed, expected_encoder_version="test-encoder-v1")
    with pytest.raises(ValueError):
        replace(original, embedding=(float("nan"),) * 384)


def test_build_result_requires_matching_public_features_for_private_sources():
    from hyperion.profile.contracts import ProfileBuildResult, ProfileSourceContribution
    from hyperion.profile.models import PlayerProfile

    public = feature()
    source = ProfileSourceContribution(
        10, 0.7, (("RPG", 0.7),), (("jrpg", 0.7),), public.feature_hash, recent_weight=12.0
    )
    result = ProfileBuildResult(PlayerProfile(101, datetime.now(UTC)), (source,), (public,))
    assert result.public_features[0].feature_hash == result.source_contributions[0].feature_hash
    assert result.source_contributions[0].recent_weight == 12.0
    with pytest.raises(ValueError, match="feature"):
        replace(result, public_features=())
