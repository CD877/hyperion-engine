"""Versioned offline freeze and canonical input/context interventions."""

import hashlib
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any, cast
from uuid import UUID

from pydantic import TypeAdapter

from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.decision.evidence_rules import render_reason
from hyperion.evaluation.adapters import FrozenInputs, FrozenRepository, build_frozen_inputs
from hyperion.evaluation.dataset import canonical, digest, read_json, validate_capture
from hyperion.evidence import EvidenceRef
from hyperion.favourites.anchor import invalid_favourite_facts
from hyperion.recommender.channels import is_eligible
from hyperion.recommender.contracts import (
    Candidate,
    GeneratedRun,
    RankingInputs,
    RunContext,
    RunRequest,
)
from hyperion.recommender.policy import preference_adjustments
from hyperion.recommender.run_adapter import generate_ranked_run_from_repository

_FROZEN = TypeAdapter(FrozenInputs)
_GENERATED = TypeAdapter(GeneratedRun)
ARMS = (
    "lifetime_only",
    "add_recent",
    "add_interests",
    "add_preferences_soft_state",
    "add_exploration",
)


def _output(path: Path, root: Path) -> Path:
    """Private derived output must be a new direct child of the dated source root."""
    if path.is_symlink() or path.resolve().parent != root.resolve() or path.exists():
        raise ValueError("derived output must be a new child of the dated directory")
    # Current typed boundary preserves the frozen exporter's permission policy.
    from hyperion.evaluation.private_directory import restrict_private_directory

    restrict_private_directory(path)
    return path.resolve()


def _write(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_bytes(canonical(value) + b"\n")
    temporary.replace(path)


def freeze_capture(source: Path, out: Path) -> dict[str, object]:
    captured = validate_capture(source)
    for row in captured["artifacts"]["recommendation_feedback.json"]:
        when = row.get("created_at") or row.get("submitted_at")
        if when and datetime.fromisoformat(when) > datetime.fromisoformat(
            captured["manifest"]["as_of"]
        ):
            raise ValueError("future feedback cannot enter frozen inputs")
    frozen = build_frozen_inputs(captured)
    target = _output(out, source.resolve().parent)
    (target / "dataset.json").write_bytes(_FROZEN.dump_json(frozen))
    source_manifest = captured["manifest"]
    manifest = {
        k: source_manifest[k]
        for k in (
            "created_at",
            "schema_revision",
            "source_sha",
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
        )
    }
    manifest.update(
        dataset_version="frozen-v1",
        status="complete",
        source_manifest_sha256=captured["manifest_sha256"],
        source_files=source_manifest["files"],
        files={
            "dataset.json": {
                "sha256": digest(target / "dataset.json"),
                "bytes": (target / "dataset.json").stat().st_size,
            }
        },
        assumptions=[
            "legacy_owned_projection_is_not_new_complete_import_evidence",
            "successful_stage_freshness_unknown",
            "historical_vectors_unverified",
            "no_relevance_or_human_outcome_labels",
        ],
    )
    _write(target / "manifest.json", manifest)
    return manifest


def load_frozen(dataset: Path) -> FrozenInputs:
    manifest = read_json(dataset / "manifest.json")
    if manifest.get("dataset_version") != "frozen-v1" or manifest.get("status") != "complete":
        raise ValueError("completed frozen-v1 dataset required")
    value = dataset / "dataset.json"
    expected = manifest["files"]["dataset.json"]
    if (
        value.is_symlink()
        or value.stat().st_size != expected["bytes"]
        or digest(value) != expected["sha256"]
    ):
        raise ValueError("frozen dataset integrity failure")
    result = _FROZEN.validate_json(value.read_bytes())
    if result.source_manifest_sha256 != manifest["source_manifest_sha256"] or len(
        {f.app_id for f in result.features}
    ) != len(result.features):
        raise ValueError("frozen source identity mismatch")
    return result


def intervention(inputs: RankingInputs, arm: str) -> RankingInputs:
    if arm not in ARMS:
        raise ValueError("unknown intervention")
    snapshot = inputs.profile_snapshot
    if arm == "lifetime_only":
        snapshot = replace(
            snapshot,
            source_contributions=tuple(
                replace(s, recent_weight=0) for s in snapshot.source_contributions
            ),
            profile=replace(
                snapshot.profile,
                external_sources=tuple(
                    replace(s, recent_weight=0) for s in snapshot.profile.external_sources
                ),
            ),
        )
    weights = (
        {}
        if arm in ARMS[:2]
        else {f: w for f, w in inputs.preferences.facet_weights.items() if w > 1}
        if arm == "add_interests"
        else inputs.preferences.facet_weights
    )
    # Hard exclusions, dislike, current membership and dismissals remain in every arm.
    states = {
        app: replace(state, status="unknown")
        if arm in ARMS[:3] and state.status in {"playing", "paused", "dropped"}
        else state
        for app, state in inputs.game_states.items()
    }
    return replace(
        inputs,
        profile_snapshot=snapshot,
        preferences=replace(inputs.preferences, facet_weights=weights),
        game_states=states,
    )


def audit_run(
    run: GeneratedRun,
    inputs: RankingInputs,
    request: RunRequest,
    features: Mapping[str, CatalogFeatureData],
    groups: Mapping[int, str],
) -> dict[str, object]:
    traces = {t.app_id: t for t in run.candidate_snapshot}
    source = {s.app_id: s for s in inputs.profile_snapshot.source_contributions}
    native = {s.source_id: s for s in inputs.profile_snapshot.profile.external_sources}
    state = claim = lineage = unknown = preference = 0
    for item in run.items:
        trace = traces.get(item.app_id)
        if not is_eligible(item.app_id, inputs, request):
            state += 1
        if (
            trace is None
            or trace.feature_hash not in features
            or not trace.eligible
            or item.score != trace.adjusted_score
        ):
            lineage += 1
            continue
        candidate = features[trace.feature_hash]
        expected_factor, _ = preference_adjustments(
            Candidate(
                candidate.app_id,
                candidate.name,
                (),
                tuple(t for t, _ in candidate.tags),
                candidate.facets,
                candidate.reviews,
                candidate.positive_ratio,
                candidate.hltb_main_hours,
                trace.pool,
                trace.channel_ids,
                trace.feature_hash,
            ),
            inputs.preferences.facet_weights,
            inputs.prefs_revision,
        )
        if (
            trace.features.get("preference_multiplier") != expected_factor
            or trace.adjusted_score != trace.base_score * expected_factor
        ):
            preference += 1
        facts = TypeAdapter(tuple[EvidenceRef, ...]).validate_python(
            tuple(dict(f) for f in cast(Any, item.explanation).get("facts", ()))
        )
        if item.shown_reason != render_reason(facts):
            claim += 1
        for ref in trace.evidence_refs:
            for link in cast(Any, ref.detail).get("source_features", ()):
                app = link["app_id"]
                if (
                    app not in source
                    or source[app].feature_hash != link["feature_hash"]
                    or link["feature_hash"] not in features
                ):
                    lineage += 1
                if app in inputs.game_states and inputs.game_states[app].enjoyment == "not_for_me":
                    claim += 1
            for link in cast(Any, ref.detail).get("external_sources", ()):
                native_source = native.get(link.get("source_id"))
                if native_source is None or dict(link) != native_source.citation():
                    lineage += 1
        claim += invalid_favourite_facts(
            cast(Any, item.explanation).get("facts", ()),
            inputs.favourites,
            app_id=item.app_id,
            facets=candidate.facets,
            tags=(tag for tag, _ in candidate.tags),
        )
        for fact in cast(Any, item.explanation).get("facts", ()):
            if (fact["kind"], fact["source"]) not in {
                ("explicit_interest", "explicit"),
                ("played_tag_overlap", "observed_play"),
                ("aggregate_similarity", "observed_play"),
                ("declared_favourite", "user_report"),
            }:
                claim += 1
                continue
            if fact["kind"] == "explicit_interest":
                detail = fact["detail"]
                facet = detail.get("facet_id")
                if not (
                    isinstance(facet, str)
                    and inputs.preferences.facet_weights.get(facet, 1.0) > 1.0
                    and type(detail.get("revision")) is int
                    and detail["revision"] == inputs.prefs_revision == inputs.preferences.revision
                    and candidate.app_id == item.app_id == trace.app_id
                    and candidate.feature_hash == trace.feature_hash
                    and detail.get("candidate_feature_hash") == trace.feature_hash
                    and facet in candidate.facets
                    and detail.get("facet") == facet.replace("_", " ")
                    and not fact["app_ids"]
                ):
                    claim += 1
            if fact["source"] == "observed_play":
                detail = fact["detail"]
                native_links = detail.get("external_sources", ())
                native_ids = set()
                native_titles = []
                for link in native_links:
                    native_source = native.get(link.get("source_id"))
                    if native_source is None or dict(link) != native_source.citation():
                        claim += 1
                        continue
                    native_ids.add(native_source.source_id)
                    native_titles.append(native_source.name)
                    if fact["kind"] == "played_tag_overlap":
                        native_left = (
                            native_source.facets
                            if detail["facet_kind"] == "facet"
                            else tuple(tag.casefold() for tag in native_source.tags)
                        )
                        native_right = (
                            candidate.facets
                            if detail["facet_kind"] == "facet"
                            else tuple(tag.casefold() for tag, _ in candidate.tags)
                        )
                        if detail["facet"] not in {
                            tag.replace("_", " ") for tag in set(native_left) & set(native_right)
                        }:
                            claim += 1
                if tuple(detail.get("source_titles", ())) != tuple(native_titles):
                    claim += 1
                if not fact["app_ids"] and not native_ids:
                    claim += 1
                for app in fact["app_ids"]:
                    if app not in source or (
                        app in inputs.game_states
                        and inputs.game_states[app].enjoyment == "not_for_me"
                    ):
                        claim += 1
                if fact["kind"] == "played_tag_overlap":
                    detail = fact["detail"]
                    for app in fact["app_ids"]:
                        if app not in source:
                            continue
                        source_feature = features[source[app].feature_hash]
                        left = (
                            source_feature.facets
                            if detail["facet_kind"] == "facet"
                            else tuple(t.casefold() for t, _ in source_feature.tags)
                        )
                        right = (
                            candidate.facets
                            if detail["facet_kind"] == "facet"
                            else tuple(t.casefold() for t, _ in candidate.tags)
                        )
                        if detail["facet"] not in {
                            s.replace("_", " ") for s in set(left) & set(right)
                        }:
                            claim += 1
                    if (
                        fact["strength"] == "supported"
                        and len(set(fact["app_ids"])) + len(native_ids) < 2
                    ):
                        claim += 1
        if any(item.explanation.get(k) is not None for k in ("risk", "best_time_to_play")) or any(
            a.status != "not_assessed"
            for a in item.context_assessments
            if a.field in {"energy", "available_minutes"}
        ):
            claim += 1
        unknown += item.explanation.get("strength") == "unknown"
    app_ids = [i.app_id for i in run.items]
    annotated = sum(app in groups for app in app_ids)
    titles = [groups[app] for app in app_ids if app in groups]
    return {
        "shown_count": len(run.items),
        "candidate_count": len(traces),
        "state_scope_violations": state,
        "explicit_preference_violations": preference,
        "unsupported_claims": claim,
        "lineage_violations": lineage,
        "unknown_evidence_count": unknown,
        "unknown_evidence_denominator": len(run.items),
        "edition_duplicates": len(titles) - len(set(titles)) if annotated == len(app_ids) else None,
        "app_id_duplicates": len(app_ids) - len(set(app_ids)),
        "title_group_annotated_items": annotated,
        "title_group_annotation_denominator": len(app_ids),
        "coverage_by_channel": dict(Counter(c for t in traces.values() for c in t.channel_ids)),
    }


async def run_comparison(dataset: Path, out: Path, policies: tuple[str, ...]) -> dict[str, object]:
    if not policies or not set(policies) <= {"legacy", "familiar-only", "evidence-v1"}:
        raise ValueError("unknown comparison policy")
    frozen = load_frozen(dataset)
    target = _output(out, dataset.resolve().parent)
    index = {f.feature_hash: f for f in frozen.features}
    rows = []
    recorded = []
    source_files = read_json(dataset / "manifest.json")["source_files"]
    for number, comparator in enumerate(frozen.comparators):
        policy = "legacy" if comparator.policy == "legacy-decision" else comparator.policy
        if policy in policies:
            name = f"recorded-{number}.json"
            _write(target / name, {"app_ids": comparator.app_ids, "artifact": comparator.artifact})
            recorded.append(
                {
                    "policy": comparator.policy,
                    "mode": comparator.mode,
                    "scope": comparator.scope,
                    "count": len(comparator.app_ids),
                    "artifact": comparator.artifact,
                    "artifact_sha256": source_files[comparator.artifact]["sha256"],
                    "file": name,
                    "output_sha256": digest(target / name),
                    "basis": "recorded_original_output",
                }
            )
    if "evidence-v1" in policies:
        for mode in ("similar", "playstyle", "mood"):
            for scope in ("library", "discovery", "either"):
                outputs = {}
                for arm in ARMS:
                    inputs = intervention(frozen.ranking, arm)
                    request = RunRequest(
                        UUID(int=3),
                        mode,
                        RunContext(discovery="balanced" if arm == ARMS[-1] else "familiar"),
                        frozen.as_of,
                        scope=scope,
                    )
                    repository = FrozenRepository(
                        frozen.features,
                        inputs,
                        request,
                        frozen.playtime,
                        expected_encoder_version=None,
                        feature_index=index,
                    )
                    start = perf_counter()
                    generated = await generate_ranked_run_from_repository(
                        repository,
                        inputs.profile_snapshot.profile.steam_id,
                        request,
                        inputs,
                        expected_encoder_version=None,
                        tag_idf=frozen.tag_idf,
                    )
                    elapsed = (perf_counter() - start) * 1000
                    name = f"{mode}-{scope}-{arm}.json"
                    serialized = _GENERATED.dump_python(generated, mode="json", warnings="error")
                    _write(target / name, serialized)
                    picks = tuple(i.app_id for i in generated.items)
                    outputs[arm] = picks
                    matched = []
                    for comparator in frozen.comparators:
                        policy = (
                            "legacy"
                            if comparator.policy == "legacy-decision"
                            else comparator.policy
                        )
                        if (
                            policy in policies
                            and comparator.mode == mode
                            and comparator.scope == scope
                        ):
                            a, b = set(picks[:20]), set(comparator.app_ids[:20])
                            matched.append(
                                {
                                    "policy": comparator.policy,
                                    "artifact": comparator.artifact,
                                    "shown_denominator": len(a),
                                    "recorded_denominator": len(b),
                                    "overlap_count": len(a & b),
                                    "jaccard": len(a & b) / len(a | b) if a | b else None,
                                }
                            )
                    rows.append(
                        {
                            "mode": mode,
                            "scope": scope,
                            "intervention": arm,
                            "input_sha256": hashlib.sha256(
                                TypeAdapter(RankingInputs).dump_json(inputs)
                            ).hexdigest(),
                            "output_sha256": digest(target / name),
                            "file": name,
                            "audit": audit_run(
                                generated, inputs, request, index, dict(frozen.title_groups)
                            ),
                            "matched_comparators": matched,
                            "offline_elapsed_ms": elapsed,
                            "retrieval_metadata": serialized["retrieval_metadata"],
                            "same_picks_as_previous": picks == outputs[ARMS[ARMS.index(arm) - 1]]
                            if arm != ARMS[0]
                            else None,
                        }
                    )
    report = {
        "schema_version": "comparison-v1",
        "source_manifest_sha256": frozen.source_manifest_sha256,
        "dataset_sha256": digest(dataset / "dataset.json"),
        "catalog_count": len(frozen.features),
        "coverage": dict(frozen.coverage),
        "arms": rows,
        "recorded_comparators": recorded,
        "precision_at10": None,
        "ndcg_at10": None,
        "recall_at300": None,
        "minority_interest_coverage_at20": None,
        "label_limitation": (
            "No relevance, minority-interest annotation or prospective outcome labels; "
            "unobserved is unknown."
        ),
        "acted_outcomes": "unassessed",
        "efficacy": "unassessed",
        "intervention_limitations": [
            "Input/context interventions; canonical fallback redistributes quotas.",
            "Recent vector retrieval is inactive with unknown freshness/unverified vectors.",
            "Hard membership/exclusion/dislike/dismissal safety remains in all arms.",
            "Legacy recommendations/familiar comparator are discovery-only; decision items "
            "are scope-projected by frozen membership.",
            "Offline adapter timings are not SQL/HTTP p95.",
        ],
    }
    # Nested metadata contains immutable mappings; Pydantic provides the supported boundary.
    encoded = TypeAdapter(dict[str, object]).dump_python(report, mode="json")
    _write(target / "report.json", encoded)
    return cast(dict[str, object], encoded)
