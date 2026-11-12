"""A declared favourite as a ranking anchor, and the property it is cited through (spec §7.6).

Pure: no SQL, no I/O. The anchor is built from one catalog feature, never from play, so
its source is ``favourite`` and it never enters the observed fingerprint. The strength a
favourite lends a reason lives here and nowhere else (``favourite_refs``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from hyperion.catalog.feature_contracts import CatalogFeatureData, is_embedding_verified
from hyperion.catalog.tag_classes import DESCRIPTOR_TAGS, MODE_TAGS
from hyperion.evidence import EvidenceRef, Strength
from hyperion.favourites.contracts import SOURCE, DeclaredFavourite
from hyperion.profile.evidence import TasteAnchor

# A favourite shapes suggestions through its few most specific tags, never a long list.
FAVOURITE_ANCHOR_TAGS = 3
# One favourite is limited evidence; this many distinct favourites sharing one property
# with a candidate is supported. Flip this constant to change the rule.
FAVOURITE_SUPPORTED_MIN = 2
CLAIM = "declared_favourite"


@dataclass(frozen=True)
class FavouriteProperty:
    """What a candidate shares with a favourite. ``kind`` is ``similar`` when it is only
    catalog similarity (a vector) with no shared facet or tag to name."""

    kind: str
    key: str
    label: str
    facet_id: str | None


SIMILAR = FavouriteProperty("similar", "", "", None)


def _idf(tag: str, tag_idf: Mapping[str, float]) -> float:
    if tag in tag_idf:
        return tag_idf[tag]
    return tag_idf.get(tag.casefold(), 1.0)


def _shaping_tags(tags: Iterable[str], tag_idf: Mapping[str, float]) -> tuple[str, ...]:
    seen: set[str] = set()
    eligible: list[str] = []
    for tag in tags:
        folded = tag.casefold()
        if folded in seen or folded in MODE_TAGS or folded in DESCRIPTOR_TAGS:
            continue
        seen.add(folded)
        eligible.append(tag)
    eligible.sort(key=lambda tag: (-_idf(tag, tag_idf), tag))
    return tuple(eligible[:FAVOURITE_ANCHOR_TAGS])


def favourite_anchor(
    feature: CatalogFeatureData,
    *,
    tag_idf: Mapping[str, float],
    expected_encoder_version: str | None,
) -> TasteAnchor | None:
    """The single-title anchor for one favourite; None when the catalog gives it nothing
    to shape suggestions with. An unverified vector never escapes: it falls back to
    facets and tags."""
    verified = bool(expected_encoder_version) and is_embedding_verified(
        feature, expected_encoder_version=expected_encoder_version or ""
    )
    embedding = tuple(feature.embedding) if verified and feature.embedding is not None else ()
    facets = tuple(feature.facets)
    tags = _shaping_tags((tag for tag, _ in feature.tags), tag_idf)
    if not (embedding or facets or tags):
        return None
    return TasteAnchor(
        app_ids=(feature.app_id,),
        embedding=embedding,
        tags=tags,
        source="favourite",
        evidence_ids=(f"fav:{feature.app_id}",),
        facets=facets,
    )


def _facet_property(facet: str) -> FavouriteProperty:
    return FavouriteProperty("facet", facet, facet.replace("_", " "), facet)


def _tag_property(tag: str) -> FavouriteProperty:
    return FavouriteProperty("tag", tag.casefold(), tag, None)


def favourite_property(
    anchor: TasteAnchor,
    *,
    candidate_facets: Iterable[str] | None = None,
    candidate_tags: Iterable[str] | None = None,
) -> FavouriteProperty:
    """The property the anchor shapes suggestions through: its first curated subgenre in
    catalog order, else its top tag, else catalog similarity alone. Given a candidate's
    own facets and tags, only a property the candidate actually shares counts."""
    if anchor.facets:
        options = [_facet_property(facet) for facet in anchor.facets]
    else:
        options = [_tag_property(tag) for tag in anchor.tags]
    if candidate_facets is None and candidate_tags is None:
        return options[0] if options else SIMILAR
    facets = set(candidate_facets or ())
    tags = {tag.casefold() for tag in candidate_tags or ()}
    for option in options:
        if option.kind == "facet" and option.key in facets:
            return option
        if option.kind == "tag" and option.key in tags:
            return option
    return SIMILAR


def favourite_ref(
    favourite: DeclaredFavourite, prop: FavouriteProperty, strength: Strength
) -> EvidenceRef:
    detail: dict[str, object] = {
        "name": favourite.name,
        "prompt_keys": favourite.prompt_keys,
        "declared_at": favourite.declared_at.isoformat(),
    }
    if prop.kind != SIMILAR.kind:
        detail.update(
            {
                "facet": prop.key,
                "facet_label": prop.label,
                "facet_kind": prop.kind,
            }
        )
        if prop.facet_id is not None:
            detail["facet_id"] = prop.facet_id
    return EvidenceRef(
        f"fav:{favourite.app_id}",
        CLAIM,
        SOURCE,
        (favourite.app_id,) if favourite.app_id > 0 else (),
        None,
        1,
        None,
        strength,
        detail,
    )


def declaration_ref(favourite: DeclaredFavourite) -> EvidenceRef:
    """The bare declaration, cited on the favourite's own excluded trace."""
    return favourite_ref(favourite, SIMILAR, "limited")


def _declared_app_id(evidence_id: object) -> int | None:
    prefix, _, tail = str(evidence_id).partition(":")
    try:
        app = int(tail)
    except ValueError:
        return None
    return app if prefix == "fav" and app != 0 else None


def invalid_favourite_facts(
    facts: Iterable[Mapping[str, Any]],
    favourites: Iterable[DeclaredFavourite],
    *,
    app_id: int,
    facets: Iterable[str],
    tags: Iterable[str],
) -> int:
    """Audit one pick's favourite facts; how many the owner's own declarations do not back.

    A fact is backed when it names a favourite the owner declared (never the pick itself),
    repeats that declaration's name, shelf keys and time, names a facet or tag the pick
    really carries, and has exactly the strength ``favourite_refs`` would give it.
    """
    declared = {favourite.app_id: favourite for favourite in favourites}
    pick_facets = set(facets)
    pick_tags = {tag.casefold() for tag in tags}
    invalid = 0
    backed: list[tuple[DeclaredFavourite, FavouriteProperty, object]] = []
    for fact in facts:
        if fact["kind"] != CLAIM:
            continue
        detail = fact["detail"]
        app = _declared_app_id(fact["evidence_id"])
        favourite = declared.get(app) if app is not None else None
        prop = SIMILAR
        shared = True
        if "facet_kind" in detail or "facet" in detail:
            kind, key, label = (
                detail.get("facet_kind"),
                detail.get("facet"),
                detail.get("facet_label"),
            )
            shared = (
                isinstance(key, str)
                and isinstance(label, str)
                and (
                    (kind == "facet" and key in pick_facets) or (kind == "tag" and key in pick_tags)
                )
            )
            if shared:
                prop = FavouriteProperty(str(kind), str(key), str(label), detail.get("facet_id"))
        if (
            favourite is None
            or app == app_id
            or fact["source"] != SOURCE
            or not shared
            or tuple(fact["app_ids"]) != ((app,) if app is not None and app > 0 else ())
            or detail.get("name") != favourite.name
            or tuple(detail.get("prompt_keys", ())) != tuple(favourite.prompt_keys)
            or detail.get("declared_at") != favourite.declared_at.isoformat()
        ):
            invalid += 1
            continue
        backed.append((favourite, prop, fact["strength"]))
    expected = favourite_refs([(favourite, prop) for favourite, prop, _ in backed])
    mismatched = (
        ref.strength != claimed for ref, (_, _, claimed) in zip(expected, backed, strict=True)
    )
    return invalid + sum(mismatched)


def favourite_refs(
    supporters: Sequence[tuple[DeclaredFavourite, FavouriteProperty]],
) -> tuple[EvidenceRef, ...]:
    """One ref per supporting favourite. A ref is ``supported`` when at least
    ``FAVOURITE_SUPPORTED_MIN`` distinct favourites share its property with the candidate;
    catalog similarity alone, or one favourite, stays ``limited``."""
    sharing: dict[tuple[str, str], set[int]] = {}
    for favourite, prop in supporters:
        if prop.kind != SIMILAR.kind:
            sharing.setdefault((prop.kind, prop.key), set()).add(favourite.app_id)
    return tuple(
        favourite_ref(
            favourite,
            prop,
            "supported"
            if prop.kind != SIMILAR.kind
            and len(sharing[(prop.kind, prop.key)]) >= FAVOURITE_SUPPORTED_MIN
            else "limited",
        )
        for favourite, prop in supporters
    )
