"""Observed unlock-burst metadata and an allowlisted public evidence projection."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from typing import TYPE_CHECKING, Literal, TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hyperion.evidence import EvidenceRef
from hyperion.immutable import plain_containers
from hyperion.profile.session_analysis import cluster_sessions

if TYPE_CHECKING:
    from hyperion.profile.affinity import AffinityProjection
    from hyperion.profile.models import PlayerProfile

SCHEMA_VERSION = "evidence-v1"


@dataclass(frozen=True)
class TasteAnchor:
    app_ids: tuple[int, ...]
    embedding: tuple[float, ...]
    tags: tuple[str, ...]
    source: Literal["lifetime", "recent", "interest", "favourite"]
    evidence_ids: tuple[str, ...]
    # Exact verified positive-weight members of this vector, not all observations.
    vector_app_ids: tuple[int, ...] = ()
    external_ids: tuple[str, ...] = ()
    vector_external_ids: tuple[str, ...] = ()
    # An interest anchor over an observed subgenre facet cites the facet, not a tag.
    facets: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "app_ids",
            "embedding",
            "tags",
            "evidence_ids",
            "vector_app_ids",
            "external_ids",
            "vector_external_ids",
            "facets",
        ):
            object.__setattr__(self, name, tuple(getattr(self, name)))


class BurstDescription(TypedDict):
    burst_count: int
    single_unlock_bursts: int
    observed_spans_seconds: tuple[float, ...]
    session_duration_hours: None
    rejected_event_count: int


def valid_unlock_events(
    events: list[tuple[int, datetime]],
    as_of: datetime,
) -> list[tuple[int, datetime]]:
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    return sorted(
        {
            (app, stamp.astimezone(UTC))
            for app, stamp in events
            if stamp.utcoffset() is not None and stamp.year >= 2009 and stamp <= as_of
        },
        key=lambda item: (item[1], item[0]),
    )


def describe_unlock_bursts(events: list[tuple[int, datetime]], as_of: datetime) -> BurstDescription:
    valid = valid_unlock_events(events, as_of)
    bursts = cluster_sessions(valid)
    return BurstDescription(
        burst_count=len(bursts),
        single_unlock_bursts=sum(b.unlocks == 1 for b in bursts),
        observed_spans_seconds=tuple((b.ended_at - b.started_at).total_seconds() for b in bursts),
        session_duration_hours=None,
        rejected_event_count=len(events) - len(valid),
    )


def observation(
    identifier: str,
    label: str,
    value: float | int | str | None,
    *,
    unit: str,
    source: str,
    sample_size: int,
    eligible_count: int | None = None,
    coverage: float | None = None,
    observed_at: datetime | None = None,
    from_time: datetime | None = None,
    to_time: datetime | None = None,
    source_class: str = "observed",
    limitations: tuple[str, ...] = (),
    app_ids: tuple[int, ...] = (),
) -> EvidenceRef:
    """One scalar public observation.

    `source_class` is observed, declared, inferred, unknown or measured; "measured"
    is reserved for provider-reported counts and durations (PSN play counts, Steam
    sync deltas), never for anything derived from unlock timestamps.
    """
    return EvidenceRef(
        identifier,
        "observation",
        source,
        app_ids,
        observed_at,
        sample_size,
        coverage,
        "unknown" if value is None else "limited",
        {
            "label": label,
            "value": value,
            "unit": unit,
            "source_class": "unknown" if value is None else source_class,
            "eligible_count": eligible_count,
            "time_coverage": {
                "from": from_time.isoformat() if from_time else None,
                "to": to_time.isoformat() if to_time else None,
            },
            "computation_version": SCHEMA_VERSION,
            "limitations": limitations,
        },
    )


def unlock_distribution_evidence(
    events: list[tuple[int, datetime]],
    *,
    timezone: str | None,
    source: str = "steam_unlock",
) -> tuple[EvidenceRef, ...]:
    """Counts describe unlock timestamps; never a preferred playing schedule."""
    if not events:
        return ()
    stamps = [stamp for _, stamp in events]
    zones: list[tuple[str, tzinfo]] = [("UTC", UTC)]
    output: list[EvidenceRef] = []
    if timezone is not None:
        try:
            zones.append((timezone, ZoneInfo(timezone)))
        except (ZoneInfoNotFoundError, ValueError):
            output.append(
                observation(
                    "local_unlock_distribution",
                    "Local unlock distribution",
                    None,
                    unit="unlocks",
                    source="none",
                    sample_size=0,
                    limitations=(
                        "Confirmed timezone data is unavailable; UTC counts remain available",
                    ),
                )
            )
    for name, zone in zones:
        local = [stamp.astimezone(zone) for stamp in stamps]
        for label, counts in (
            ("weekday", Counter(stamp.weekday() for stamp in local)),
            ("hour", Counter(stamp.hour for stamp in local)),
        ):
            # Each bucket is a scalar observation, keeping the public schema narrow.
            for bucket, count in sorted(counts.items()):
                output.append(
                    observation(
                        f"unlock_{label}:{name}:{bucket}",
                        f"Observed unlock {label} {bucket} ({name})",
                        count,
                        unit="unlocks",
                        source=source,
                        sample_size=len(stamps),
                        from_time=min(stamps),
                        to_time=max(stamps),
                        limitations=("Unlock times do not establish playing times or preferences",),
                    )
                )
    return tuple(output)


def profile_evidence_out(
    profile: PlayerProfile,
    profile_version: str,
    *,
    affinity: AffinityProjection | None = None,
) -> dict[str, object]:
    """Explicit allowlist: private vectors, weights, spans and legacy traits never leak."""
    observations: list[dict[str, object]] = []
    for ref in profile.evidence:
        if ref.kind != "observation":
            continue
        detail = ref.detail
        observations.append(
            {
                "id": ref.evidence_id,
                "label": detail["label"],
                "value": detail["value"],
                "unit": detail["unit"],
                "source_class": detail["source_class"],
                "sample_size": ref.sample_size,
                "eligible_count": detail["eligible_count"],
                "coverage": ref.coverage,
                "source": ref.source,
                "observed_at": ref.observed_at.isoformat() if ref.observed_at else None,
                "time_coverage": plain_containers(detail["time_coverage"]),
                "computation_version": SCHEMA_VERSION,
                "limitations": plain_containers(detail["limitations"]),
            }
        )
    # Group supported observed interests by tag, with source-title citations.
    support: dict[str, set[str]] = {}
    examples: dict[str, set[str]] = {}
    refs: dict[str, set[str]] = {}
    interest_refs = affinity.evidence if affinity is not None else profile.evidence
    for ref in interest_refs:
        if ref.kind != "observed_play":
            continue
        tags = ref.detail.get("tags", ())
        if not isinstance(tags, tuple):
            continue
        for tag in tags:
            support.setdefault(str(tag), set()).update(f"catalog:{app}" for app in ref.app_ids)
            native_id = ref.detail.get("external_source_id")
            if isinstance(native_id, str):
                support[str(tag)].add(native_id)
            name = ref.detail.get("name")
            if isinstance(name, str):
                examples.setdefault(str(tag), set()).add(name)
            refs.setdefault(str(tag), set()).add(ref.evidence_id)
    interests = [
        {
            "facet": tag,
            "source": "observed_play",
            "supporting_title_count": len(apps),
            "evidence_ids": sorted(refs[tag]),
            "title_examples": sorted(examples.get(tag, ()))[:5],
        }
        for tag, apps in sorted(
            support.items(),
            key=lambda pair: (
                -(
                    (
                        affinity.genre_fingerprint
                        if affinity is not None
                        else profile.genre_fingerprint
                    ).get(pair[0], 0)
                ),
                pair[0],
            ),
        )
    ]
    interests.extend(
        {
            "facet": str(ref.detail["facet"]),
            "source": "explicit",
            "supporting_title_count": 0,
            "evidence_ids": [ref.evidence_id],
        }
        for ref in interest_refs
        if ref.kind == "interest" and ref.source == "explicit"
    )
    measured_session = any(
        row["id"] == "measured_mean_session_minutes" and row["value"] is not None
        for row in observations
    )
    return {
        "schema_version": profile.profile_schema_version,
        "profile_version": profile_version,
        "observations": observations,
        "interests": interests,
        "unavailable": [
            *(() if measured_session else ("session_duration",)),
            "difficulty_preference",
        ],
    }
