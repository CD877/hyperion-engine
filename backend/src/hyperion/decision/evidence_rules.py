"""Deterministic evidence assessment; scores and arbitrary prose are never inputs.

Only resolve_reason_refs creates new canonical affinity claims. Its compact refs
link retained source contributions and public feature hashes without copying tags
or vectors. Historical issued items and the legacy classifier are untouched.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from hyperion.catalog.tag_classes import DESCRIPTOR_TAGS, MODE_TAGS
from hyperion.decision.verdicts import Verdict
from hyperion.evidence import EvidenceRef, Ownership, Strength
from hyperion.preferences.contracts import Enjoyment, GameStatus
from hyperion.recommender.contracts import Candidate, CandidateTrace, RankingInputs
from hyperion.recommender.tag_idf import IDF_CEILING

AffinityReasonCode = Literal[
    "explicit_interest", "played_tag_overlap", "aggregate_similarity", "declared_favourite"
]
ReasonCode = Literal[
    "explicit_interest",
    "played_tag_overlap",
    "aggregate_similarity",
    "declared_favourite",
    "exploration",
    "reported_played_elsewhere",
    "reported_excluded",
    "reported_not_for_me",
    "reported_completed",
]


@dataclass(frozen=True)
class DecisionEvidence:
    ownership: Ownership
    explicit_state: GameStatus | None
    has_affinity: bool
    affinity_refs: tuple[EvidenceRef, ...]
    catalog_coverage: float | None
    excluded: bool = False
    enjoyment: Enjoyment | None = None


@dataclass(frozen=True)
class DecisionAssessment:
    verdict: Verdict
    evidence_strength: Strength
    reason_codes: tuple[ReasonCode, ...]
    actionable: bool = True


def native_citations(ref: EvidenceRef) -> tuple[Mapping[str, object], ...]:
    values = ref.detail.get("external_sources", ())
    if not isinstance(values, tuple):
        return ()
    return tuple(
        value
        for value in values
        if isinstance(value, Mapping)
        and value.get("platform") == "playstation"
        and isinstance(value.get("source_id"), str)
        and isinstance(value.get("name"), str)
        and isinstance(value.get("feature_hash"), str)
    )


def _claim(ref: EvidenceRef) -> AffinityReasonCode | None:
    if (
        ref.kind == "explicit_interest"
        and ref.source == "explicit"
        and isinstance(ref.detail.get("facet"), str)
    ):
        return "explicit_interest"
    if (
        ref.kind == "played_tag_overlap"
        and ref.source == "observed_play"
        and (ref.app_ids or native_citations(ref))
        and isinstance(ref.detail.get("facet"), str)
    ):
        return "played_tag_overlap"
    if (
        ref.kind == "aggregate_similarity"
        and ref.source == "observed_play"
        and (ref.app_ids or native_citations(ref))
    ):
        return "aggregate_similarity"
    if _declared_app(ref) is not None and isinstance(ref.detail.get("name"), str):
        return "declared_favourite"
    return None


def classify_evidence(evidence: DecisionEvidence) -> DecisionAssessment:
    """Strength describes evidence support, never enjoyment or buying certainty."""
    refs = tuple(ref for ref in evidence.affinity_refs if _claim(ref))
    strength: Strength = "unknown"
    if refs:
        strength = (
            "supported"
            if any(
                _claim(ref) == "explicit_interest"
                or (
                    _claim(ref) == "played_tag_overlap"
                    and len(set(ref.app_ids)) + len(native_citations(ref)) >= 2
                )
                # The strength rule for favourites lives in favourites.anchor.favourite_refs.
                or (_claim(ref) == "declared_favourite" and ref.strength == "supported")
                for ref in refs
            )
            else "limited"
        )
    codes: tuple[ReasonCode, ...] = tuple(
        dict.fromkeys(code for ref in refs if (code := _claim(ref)) is not None)
    ) or ("exploration",)
    # These compatibility verdicts describe testimony only in optional history.
    if evidence.explicit_state == "played_elsewhere":
        return DecisionAssessment(
            Verdict.ALREADY_PLAYED_RISK, strength, ("reported_played_elsewhere",), False
        )
    if evidence.excluded or evidence.enjoyment == "not_for_me":
        return DecisionAssessment(
            Verdict.LIKELY_BOUNCE,
            strength,
            ("reported_excluded" if evidence.excluded else "reported_not_for_me",),
            False,
        )
    if evidence.explicit_state == "completed":
        return DecisionAssessment(Verdict.WAIT_FOR_SALE, strength, ("reported_completed",), False)
    verdict = Verdict.WAIT_FOR_SALE
    if strength == "supported":
        if evidence.ownership == "owned":
            verdict = Verdict.PLAY_NEXT
        elif evidence.ownership == "unowned":
            verdict = Verdict.BUY_OR_WISHLIST
    return DecisionAssessment(verdict, strength, tuple(code for code in codes if code))


def _favourite_names(names: list[str]) -> str:
    """One name, two, or the first two and a count; the owner's own names, never a prompt."""
    if len(names) == 1:
        return f"{names[0]}, one of the favourites you named"
    if len(names) == 2:
        return f"{names[0]} and {names[1]}, favourites you named"
    return f"{names[0]} and {names[1]} and {len(names) - 2} more, favourites you named"


def _favourite_reason(refs: tuple[EvidenceRef, ...]) -> str:
    """Name the property the favourites share with the pick, else catalog similarity alone.

    Never says played, never quotes the shelf prompt. Favourites that share the named
    property are the ones named; the rest stay in the cited facts.
    """
    favourites = [ref for ref in refs if _claim(ref) == "declared_favourite"]
    shared = next((ref for ref in favourites if ref.detail.get("facet_label")), None)
    if shared is None:
        return (
            "Catalog similarity to "
            + _favourite_names([str(ref.detail["name"]) for ref in favourites])
            + "; evidence is limited."
        )
    key = (shared.detail.get("facet_kind"), shared.detail.get("facet"))
    names = [
        str(ref.detail["name"])
        for ref in favourites
        if (ref.detail.get("facet_kind"), ref.detail.get("facet")) == key
    ]
    return f"Shares {shared.detail['facet_label']} with {_favourite_names(names)}."


def render_reason(refs: tuple[EvidenceRef, ...]) -> str:
    """Render allowlisted stable claims, never legacy free strings or score traits."""
    for ref in refs:
        code = _claim(ref)
        if code == "declared_favourite":
            return _favourite_reason(refs)
        if code == "explicit_interest":
            return f"You declared an interest in {ref.detail['facet']}."
        if code == "played_tag_overlap":
            titles = ", ".join(
                [
                    *(
                        f"Steam app {app}" if app > 0 else "a PlayStation catalog title"
                        for app in dict.fromkeys(ref.app_ids)
                    ),
                    *(str(s["name"]) + " (PlayStation)" for s in native_citations(ref)),
                ]
            )
            label = ref.detail.get("facet_label") or ref.detail["facet"]
            return f"Shares {label} catalog tags or facets with played titles: {titles}."
        if code == "aggregate_similarity":
            native = native_citations(ref)
            if native:
                return (
                    "Catalog similarity to your played history, including "
                    + ", ".join(str(s["name"]) + " (PlayStation)" for s in native)
                    + "; evidence is limited."
                )
            return (
                "Catalog similarity to an aggregate of retained positive-play evidence; "
                "evidence is limited."
            )
    return "An exploratory pick; evidence is limited."


def _select_claim(
    shared: Mapping[tuple[str, str], set[int | str]], tag_idf: Mapping[str, float] | None
) -> tuple[tuple[str, str], set[int | str]]:
    """The most specific property shared with at least two titles, else the most shared.

    Specificity is the catalog IDF of a tag; a facet is subgenre-level by construction
    and ranks at the IDF ceiling; descriptor tags rank after every other supported
    property. "Action" is shared with nearly everything a player owns, so without this
    rule it names almost every reason. Without an IDF (offline callers that have none)
    the most-shared property is kept, exactly as before.
    """
    if tag_idf:
        idf = {tag.casefold(): float(value) for tag, value in tag_idf.items()}
        supported = [(key, ids) for key, ids in shared.items() if len(ids) >= 2]
        if supported:
            return min(
                supported,
                key=lambda pair: (
                    pair[0][0] == "tag" and pair[0][1] in DESCRIPTOR_TAGS,
                    -(IDF_CEILING if pair[0][0] == "facet" else idf.get(pair[0][1], 1.0)),
                    -len(pair[1]),
                    pair[0],
                ),
            )
    return min(shared.items(), key=lambda pair: (-len(pair[1]), pair[0]))


def _has_catalog_ref(trace: CandidateTrace, candidate: Candidate | None) -> bool:
    """The candidate and its trace agree, and the trace cites the candidate's own feature."""
    return (
        candidate is not None
        and candidate.app_id == trace.app_id
        and candidate.feature_hash == trace.feature_hash
        and any(
            e.kind == "catalog_candidate"
            and e.source == "catalog"
            and e.app_ids == (trace.app_id,)
            and e.detail.get("feature_hash") == trace.feature_hash
            for e in trace.evidence_refs
        )
    )


def _declared_app(ref: EvidenceRef) -> int | None:
    """The favourite a `declared_favourite` ref names, from its own `fav:` id."""
    if ref.kind != "declared_favourite" or ref.source != "user_report":
        return None
    prefix, _, tail = ref.evidence_id.partition(":")
    try:
        app = int(tail)
    except ValueError:
        return None
    return app if prefix == "fav" and app != 0 else None


def _favourite_refs(trace: CandidateTrace, inputs: RankingInputs) -> tuple[EvidenceRef, ...]:
    """The favourites cited on this pick: declared by the owner, never the pick itself."""
    declared = {f.app_id for f in inputs.favourites}
    refs = {
        app: ref
        for ref in trace.evidence_refs
        if (app := _declared_app(ref)) is not None
        and app in declared
        and app != trace.app_id
        and isinstance(ref.detail.get("name"), str)
    }
    return tuple(refs[app] for app in sorted(refs))


def resolve_reason_refs(
    trace: CandidateTrace,
    inputs: RankingInputs,
    candidate: Candidate | None,
    *,
    tag_idf: Mapping[str, float] | None = None,
) -> tuple[EvidenceRef, ...]:
    """The one claim a pick cites. Order: a declared interest, then played titles that
    share a property (at least two), then favourites the owner named, then the rest.

    A favourite is cited as one the owner named, never as played; this ordering is the
    one place it can be moved.
    """
    refs = _affinity_refs(trace, inputs, candidate, tag_idf=tag_idf)
    first = refs[0] if refs else None
    if first is not None and (
        first.kind == "explicit_interest"
        or (first.kind == "played_tag_overlap" and first.strength == "supported")
    ):
        return refs
    if not _has_catalog_ref(trace, candidate):
        return ()
    return _favourite_refs(trace, inputs) or refs


def _affinity_refs(
    trace: CandidateTrace,
    inputs: RankingInputs,
    candidate: Candidate | None,
    *,
    tag_idf: Mapping[str, float] | None = None,
) -> tuple[EvidenceRef, ...]:
    """Resolve cited examples only; source-count/sample_size cannot prove a facet.

    The canonical pipeline has already verified source public features through
    its sole AffinityProjection. Match its immutable hashes and current positive
    contributions again here. Missing candidate/source facts fail closed.
    """
    if candidate is None or not _has_catalog_ref(trace, candidate):
        return ()
    for ref in trace.evidence_refs:
        if ref.kind != "explicit_preferences" or ref.source != "explicit":
            continue
        facets = sorted(
            f for f in candidate.facets if inputs.preferences.facet_weights.get(f, 1.0) > 1.0
        )
        if facets and ref.detail.get("revision") == inputs.prefs_revision:
            return (
                EvidenceRef(
                    ref.evidence_id,
                    "explicit_interest",
                    "explicit",
                    (),
                    None,
                    0,
                    None,
                    "supported",
                    {
                        "facet": facets[0].replace("_", " "),
                        "facet_id": facets[0],
                        "revision": inputs.prefs_revision,
                        "candidate_feature_hash": trace.feature_hash,
                    },
                ),
            )
    observed = next(
        (
            e
            for e in trace.evidence_refs
            if e.kind == "observed_affinity"
            and e.source == "observed_play"
            and e.detail.get("profile_snapshot_id") == str(inputs.profile_snapshot.snapshot_id)
        ),
        None,
    )
    if observed is None:
        return ()
    links = observed.detail.get("source_features")
    if not isinstance(links, tuple):
        return ()
    from collections.abc import Mapping

    hashes = {
        link.get("app_id"): link.get("feature_hash") for link in links if isinstance(link, Mapping)
    }
    sources = tuple(
        s
        for s in inputs.profile_snapshot.source_contributions
        if s.app_id in observed.app_ids
        and s.app_id != trace.app_id  # a title never cites itself
        and hashes.get(s.app_id) == s.feature_hash
        and s.base_weight > 0
        and not (
            s.app_id in inputs.game_states
            and inputs.game_states[s.app_id].enjoyment == "not_for_me"
        )
    )
    external_links = native_citations(observed)
    external_hashes = {s["source_id"]: s["feature_hash"] for s in external_links}
    external = tuple(
        s
        for s in inputs.profile_snapshot.profile.external_sources
        if external_hashes.get(s.source_id) == s.feature_hash
    )
    shared: dict[tuple[str, str], set[int | str]] = defaultdict(set)
    candidate_tags = {tag.casefold() for tag in candidate.tags} - MODE_TAGS
    # Only a positive actual selected overlap component may supply a claim.
    tag_selected = (trace.features.get("tag_overlap") or 0) > 0 and trace.features.get(
        "tag_overlap"
    ) == trace.features.get("overlap")
    facet_selected = (trace.features.get("facet_overlap") or 0) > 0 and trace.features.get(
        "facet_overlap"
    ) == trace.features.get("overlap")
    for source in sources:
        if tag_selected:
            for tag, weight in source.tag_contributions:
                if weight > 0 and tag.casefold() in candidate_tags:
                    shared[("tag", tag.casefold())].add(source.app_id)
        if facet_selected:
            for facet, weight in source.facet_contributions:
                if weight > 0 and facet in candidate.facets:
                    shared[("facet", facet)].add(source.app_id)
    for native_source in external:
        if tag_selected:
            for tag, weight in native_source.tag_contributions:
                if weight > 0 and tag.casefold() in candidate_tags:
                    shared[("tag", tag.casefold())].add(native_source.source_id)
        if facet_selected:
            for facet, weight in native_source.facet_contributions:
                if weight > 0 and facet in candidate.facets:
                    shared[("facet", facet)].add(native_source.source_id)
    if shared:
        (kind, facet), ids = _select_claim(shared, tag_idf)
        selected = tuple(sorted(app for app in ids if isinstance(app, int)))
        native_selected = tuple(s for s in external if s.source_id in ids)
        # The audited claim stays the casefolded shared key; the label is the catalog's
        # own casing of that tag ("2D Fighter"), taken from the cited sources so every
        # card that shares the property prints it the same way, or the facet id for the
        # UI's facet names.
        casings = Counter(
            tag
            for s in sources
            if s.app_id in ids
            for tag, _ in s.tag_contributions
            if tag.casefold() == facet
        )
        label = (
            (
                casings.most_common(1)[0][0]
                if casings
                else next((t for t in candidate.tags if t.casefold() == facet), facet)
            )
            if kind == "tag"
            else facet.replace("_", " ")
        )
        return (
            EvidenceRef(
                observed.evidence_id,
                "played_tag_overlap",
                "observed_play",
                selected,
                None,
                observed.sample_size,
                observed.coverage,
                "supported" if len(ids) >= 2 else "limited",
                {
                    "facet": facet.replace("_", " "),
                    "facet_kind": kind,
                    "facet_label": label,
                    **({"facet_id": facet} if kind == "facet" else {}),
                    "external_sources": tuple(s.citation() for s in native_selected),
                    "source_titles": tuple(s.name for s in native_selected),
                    "candidate_feature_hash": trace.feature_hash,
                    "profile_snapshot_id": str(inputs.profile_snapshot.snapshot_id),
                    "source_features": tuple(
                        {"app_id": s.app_id, "feature_hash": s.feature_hash}
                        for s in sources
                        if s.app_id in ids
                    ),
                },
            ),
        )
    # R3's vector contributor membership is already selected, bounded and verified;
    # preserve aggregate-only semantics. It never proves a shared facet.
    if observed.detail.get("basis") == "aggregate_anchor_support" and (sources or external):
        return (
            EvidenceRef(
                observed.evidence_id,
                "aggregate_similarity",
                "observed_play",
                tuple(s.app_id for s in sources),
                None,
                observed.sample_size,
                observed.coverage,
                "limited",
                {
                    "profile_snapshot_id": str(inputs.profile_snapshot.snapshot_id),
                    "per_title_similarity_assessed": False,
                    "external_sources": tuple(s.citation() for s in external),
                    "source_titles": tuple(s.name for s in external),
                    "source_features": tuple(
                        {"app_id": s.app_id, "feature_hash": s.feature_hash} for s in sources
                    ),
                },
            ),
        )
    return ()
