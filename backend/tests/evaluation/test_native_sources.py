"""Offline comparisons must retain the same native-source evidence rules as serving."""

from dataclasses import replace

import pytest
from tests.profile.test_native_sources import native_profile
from tests.recommender.test_channels import Repository, feature, inputs, request

from hyperion.evaluation.runner import audit_run, intervention
from hyperion.recommender.run_adapter import generate_ranked_run_from_repository


def native_inputs():
    profile = native_profile()
    second = replace(
        profile.external_sources[0],
        source_id="playstation:demons-souls",
        name="Demon's Souls",
        source_keys=("demons-souls",),
    )
    profile = replace(profile, external_sources=(*profile.external_sources, second))
    data = inputs(membership=frozenset())
    return replace(data, profile_snapshot=replace(data.profile_snapshot, profile=profile))


def test_lifetime_comparison_removes_native_recent_boost_without_losing_history():
    data = native_inputs()
    assert all(s.recent_weight > 0 for s in data.profile_snapshot.profile.external_sources)
    lifetime = intervention(data, "lifetime_only")
    assert all(s.recent_weight == 0 for s in lifetime.profile_snapshot.profile.external_sources)
    assert [s.name for s in lifetime.profile_snapshot.profile.external_sources] == [
        "Bloodborne",
        "Demon's Souls",
    ]
    assert all(s.recent_weight > 0 for s in data.profile_snapshot.profile.external_sources)
    assert intervention(data, "add_recent").profile_snapshot == data.profile_snapshot


async def native_run():
    data = native_inputs()
    repo = Repository([feature(20, ("Action RPG", "Souls-like"))])
    req = request(mode="playstyle")
    generated = await generate_ranked_run_from_repository(
        repo, 101, req, data, expected_encoder_version=None
    )
    return data, req, generated, {f.feature_hash: f for f in repo.saved}


async def test_audit_accepts_supported_console_only_reason_without_fake_catalog_ids():
    data, req, generated, features = await native_run()
    assert generated.items[0].explanation["strength"] == "supported"
    assert generated.items[0].explanation["facts"][0]["app_ids"] == ()
    audit = audit_run(generated, data, req, features, {})
    assert audit["unsupported_claims"] == 0
    assert audit["lineage_violations"] == 0


@pytest.mark.parametrize("field,value", [("feature_hash", "forged"), ("source_id", "absent")])
async def test_audit_rejects_native_lineage_not_in_the_captured_profile(field, value):
    data, req, generated, features = await native_run()
    trace = generated.candidate_snapshot[0]
    refs = list(trace.evidence_refs)
    index = next(i for i, ref in enumerate(refs) if ref.detail.get("external_sources"))
    detail = dict(refs[index].detail)
    links = [dict(link) for link in detail["external_sources"]]
    links[0][field] = value
    detail["external_sources"] = tuple(links)
    refs[index] = replace(refs[index], detail=detail)
    changed = replace(generated, candidate_snapshot=(replace(trace, evidence_refs=tuple(refs)),))
    assert audit_run(changed, data, req, features, {})["lineage_violations"] > 0
