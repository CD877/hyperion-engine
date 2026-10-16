from dataclasses import replace

from tests.recommender.test_pipeline_parity import cand, data, feature, rank, req

from hyperion.evaluation.runner import audit_run
from hyperion.recommender.run_adapter import build_generated_run


def test_audit_detects_changed_claim_and_ignored_explicit_preference():
    sources = (feature(1, ("JRPG",)), feature(2, ("JRPG",)))
    inputs = data(sources, weights={"jrpg": 0.25})
    candidate = cand(10, ("JRPG",), facets=("jrpg",))
    traces = rank([candidate], inputs, features=sources)
    generated = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="fixed", candidates=(candidate,)
    )
    features = {f.feature_hash: f for f in sources}
    public = feature(10, ("JRPG",))
    features[traces[0].feature_hash] = public
    assert audit_run(generated, inputs, req(), features, {})["explicit_preference_violations"] == 0
    changed = replace(
        generated,
        items=(replace(generated.items[0], shown_reason="Invented measured session suitability"),),
    )
    assert audit_run(changed, inputs, req(), features, {})["unsupported_claims"] == 1
    badtrace = replace(traces[0], features={**traces[0].features, "preference_multiplier": 1.0})
    changed = replace(generated, candidate_snapshot=(badtrace,))
    assert audit_run(changed, inputs, req(), features, {})["explicit_preference_violations"] == 1
