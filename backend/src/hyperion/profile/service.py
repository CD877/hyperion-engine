"""Immutable observed-profile storage; no inference or current-affinity policy."""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.feature_contracts import canonical_json
from hyperion.catalog.store import retain_public_features
from hyperion.data_versions import get_catalog_version, get_data_versions
from hyperion.evidence import EvidenceRef
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.profile_snapshot import ProfileSnapshotRow, ProfileSourceFeature
from hyperion.preferences.contracts import PreferencesOut
from hyperion.preferences.service import get_preferences, list_game_states
from hyperion.profile.contracts import (
    ProfileBuildResult,
    ProfileSnapshot,
    ProfileSourceContribution,
)
from hyperion.profile.models import PlayerProfile

if TYPE_CHECKING:
    from hyperion.profile.affinity import AffinityProjection

Builder = Callable[..., Awaitable[ProfileBuildResult]]


class InputsChanged(Exception):
    """Retryable version conflict; existing immutable snapshots remain intact."""


async def current_membership(
    session: AsyncSession, steam_id: int, generation: UUID
) -> frozenset[int] | None:
    exists = await session.scalar(
        select(LibraryMembershipSnapshot.id)
        .where(
            LibraryMembershipSnapshot.steam_id == steam_id,
            LibraryMembershipSnapshot.auth_generation == generation,
            LibraryMembershipSnapshot.complete.is_(True),
        )
        .limit(1)
    )
    if exists is None:
        return None
    return frozenset(
        (
            await session.scalars(
                select(CurrentLibraryMembership.app_id).where(
                    CurrentLibraryMembership.steam_id == steam_id,
                    CurrentLibraryMembership.auth_generation == generation,
                    CurrentLibraryMembership.present.is_(True),
                )
            )
        ).all()
    )


async def _hydrate(session: AsyncSession, row: ProfileSnapshotRow) -> ProfileSnapshot:
    sources = (
        await session.scalars(
            select(ProfileSourceFeature)
            .where(ProfileSourceFeature.snapshot_id == row.id)
            .order_by(ProfileSourceFeature.app_id)
        )
    ).all()
    return ProfileSnapshot(
        row.id,
        row.profile_version,
        TypeAdapter(PlayerProfile).validate_python(row.profile),
        row.builder_version,
        row.ingestion_revision,
        row.catalog_version,
        tuple(
            ProfileSourceContribution(
                s.app_id,
                s.base_weight,
                tuple(sorted(s.tag_contributions.items())),
                tuple(sorted(s.facet_contributions.items())),
                s.feature_hash,
                s.recent_weight,
            )
            for s in sources
        ),
    )


def profile_cache_identity(
    *,
    auth_generation: UUID,
    ingestion_revision: int,
    catalog_version: str,
    builder_version: str,
    as_of: datetime,
    declared_inputs: PreferencesOut,
    expected_encoder_version: str | None,
) -> tuple[dict[str, Any], str]:
    """One deterministic observed-input identity for builds and non-building status reads."""
    key = {
        "account": str(auth_generation),
        "ingestion": ingestion_revision,
        "catalog": catalog_version,
        "builder": builder_version,
        "day": as_of.astimezone(UTC).date().isoformat(),
        "declared": declared_inputs.declared_input_revision,
        "timezone": declared_inputs.timezone,
        "minutes": declared_inputs.typical_available_minutes,
        "encoder": expected_encoder_version,
    }
    return key, hashlib.sha256(canonical_json(key).encode()).hexdigest()


@dataclass(frozen=True)
class CurrentProfileIdentity:
    expected_profile_version: str
    builder_version: str
    ingestion_revision: int
    catalog_version: str
    preferences: PreferencesOut
    state_revision: int
    feedback_revision: int


@dataclass(frozen=True)
class CurrentProfileSnapshot:
    snapshot: ProfileSnapshot | None
    identity: CurrentProfileIdentity

    @property
    def expected_profile_version(self) -> str:
        return self.identity.expected_profile_version

    @property
    def builder_version(self) -> str:
        return self.identity.builder_version


async def get_current_profile_identity(
    session: AsyncSession,
    steam_id: int,
    as_of: datetime,
    *,
    expected_auth_generation: UUID,
) -> CurrentProfileIdentity:
    """Metadata only: no profile/source hydration, build or initial private row write.

    SHARE is sufficient for readers and never upgrades a preceding D3 read lock.
    Writers already holding UPDATE retain it through capture/finalization.
    """
    from hyperion.catalog.encoder import verified_encoder_version
    from hyperion.data_versions import lock_account
    from hyperion.models.data_version import UserDataVersion
    from hyperion.profile.builder import BUILDER_VERSION

    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone aware")
    await lock_account(session, steam_id, expected_auth_generation, read=True)
    versions = await session.scalar(
        select(UserDataVersion)
        .where(
            UserDataVersion.steam_id == steam_id,
            UserDataVersion.auth_generation == expected_auth_generation,
        )
        .execution_options(populate_existing=True)
    )
    preferences = await get_preferences(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    catalog = await get_catalog_version(session)
    ingestion = versions.ingestion_revision if versions else 0
    _, version = profile_cache_identity(
        auth_generation=expected_auth_generation,
        ingestion_revision=ingestion,
        catalog_version=catalog,
        builder_version=BUILDER_VERSION,
        as_of=as_of,
        declared_inputs=preferences,
        expected_encoder_version=verified_encoder_version(),
    )
    return CurrentProfileIdentity(
        version,
        BUILDER_VERSION,
        ingestion,
        catalog,
        preferences,
        versions.state_revision if versions else 0,
        versions.feedback_revision if versions else 0,
    )


async def get_current_profile_snapshot(
    session: AsyncSession,
    steam_id: int,
    as_of: datetime,
    *,
    expected_auth_generation: UUID,
) -> CurrentProfileSnapshot:
    identity = await get_current_profile_identity(
        session, steam_id, as_of, expected_auth_generation=expected_auth_generation
    )
    row = await session.scalar(
        select(ProfileSnapshotRow).where(
            ProfileSnapshotRow.steam_id == steam_id,
            ProfileSnapshotRow.auth_generation == expected_auth_generation,
            ProfileSnapshotRow.profile_version == identity.expected_profile_version,
        )
    )
    return CurrentProfileSnapshot(await _hydrate(session, row) if row else None, identity)


async def get_latest_profile_evidence(
    session: AsyncSession,
    steam_id: int,
    as_of: datetime,
    *,
    expected_auth_generation: UUID,
) -> tuple[EvidenceRef, ...] | None:
    """The newest snapshot's observation refs for the current inputs; None when there is none.

    The profile version includes the day, but the facts a report read needs do not: any
    snapshot with the current builder, ingestion revision and catalog version carries the
    same observations, and ages are worked out from the read's own `as_of`. This never
    builds or hydrates the per-source arrays.
    """
    identity = await get_current_profile_identity(
        session, steam_id, as_of, expected_auth_generation=expected_auth_generation
    )
    stored = await session.scalar(
        select(ProfileSnapshotRow.profile)
        .where(
            ProfileSnapshotRow.steam_id == steam_id,
            ProfileSnapshotRow.auth_generation == expected_auth_generation,
            ProfileSnapshotRow.builder_version == identity.builder_version,
            ProfileSnapshotRow.ingestion_revision == identity.ingestion_revision,
            ProfileSnapshotRow.catalog_version == identity.catalog_version,
        )
        .order_by(ProfileSnapshotRow.as_of.desc())
        .limit(1)
    )
    if stored is None:
        return None
    return TypeAdapter(PlayerProfile).validate_python(stored).evidence


async def get_profile_snapshot(
    session: AsyncSession,
    steam_id: int,
    as_of: datetime,
    *,
    expected_auth_generation: UUID,
    builder: Builder | None = None,
    builder_version: str | None = None,
) -> ProfileSnapshot:
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone aware")
    as_of = as_of.astimezone(UTC)
    if builder is None or builder_version is None:
        # R1 owns this producer and its semantic version. No duplicate inference fallback.
        from importlib import import_module

        producer = import_module("hyperion.profile.builder")

        builder = builder or cast(Builder, producer.build_evidence_profile)
        builder_version = builder_version or cast(str, producer.BUILDER_VERSION)
    from hyperion.catalog.encoder import verified_encoder_version

    for _ in range(2):
        encoder_version = verified_encoder_version()
        versions = await get_data_versions(
            session, steam_id, expected_auth_generation=expected_auth_generation
        )
        preferences = await get_preferences(
            session, steam_id, expected_auth_generation=expected_auth_generation
        )
        catalog = await get_catalog_version(session)
        ingestion = versions.ingestion_revision
        key, version = profile_cache_identity(
            auth_generation=expected_auth_generation,
            ingestion_revision=ingestion,
            catalog_version=catalog,
            builder_version=builder_version,
            as_of=as_of,
            declared_inputs=preferences,
            expected_encoder_version=encoder_version,
        )
        existing = await session.scalar(
            select(ProfileSnapshotRow).where(
                ProfileSnapshotRow.steam_id == steam_id,
                ProfileSnapshotRow.auth_generation == expected_auth_generation,
                ProfileSnapshotRow.profile_version == version,
            )
        )
        if existing is not None:
            return await _hydrate(session, existing)
        result = await builder(
            session,
            steam_id,
            as_of=as_of,
            declared_inputs=preferences,
            expected_encoder_version=encoder_version,
            current_owned_app_ids=await current_membership(
                session, steam_id, expected_auth_generation
            ),
        )
        # No provider I/O occurs in builder; account lock serializes private mutations.
        await session.refresh(versions)
        after = await get_preferences(
            session, steam_id, expected_auth_generation=expected_auth_generation
        )
        if (
            versions.ingestion_revision != ingestion
            or verified_encoder_version() != encoder_version
            or await get_catalog_version(session, lock=True) != catalog
            or after.declared_input_revision != preferences.declared_input_revision
            or after.timezone != preferences.timezone
            or after.typical_available_minutes != preferences.typical_available_minutes
        ):
            continue
        await retain_public_features(session, result.public_features)
        row = ProfileSnapshotRow(
            id=uuid4(),
            steam_id=steam_id,
            auth_generation=expected_auth_generation,
            profile_version=version,
            builder_version=builder_version,
            ingestion_revision=ingestion,
            catalog_version=catalog,
            declared_input_revision=preferences.declared_input_revision,
            confirmed_timezone=preferences.timezone,
            as_of=as_of,
            profile=cast(
                dict[str, Any],
                TypeAdapter(PlayerProfile).dump_python(
                    result.profile, mode="json", warnings="error"
                ),
            ),
            provenance={"input_key": key},
        )
        session.add(row)
        await session.flush()
        for source in result.source_contributions:
            session.add(
                ProfileSourceFeature(
                    steam_id=steam_id,
                    auth_generation=expected_auth_generation,
                    snapshot_id=row.id,
                    app_id=source.app_id,
                    feature_hash=source.feature_hash,
                    base_weight=source.base_weight,
                    recent_weight=source.recent_weight,
                    tag_contributions=dict(source.tag_contributions),
                    facet_contributions=dict(source.facet_contributions),
                )
            )
        await session.flush()
        return await _hydrate(session, row)
    raise InputsChanged("inputs_changed")


async def get_last_profile_snapshot(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> ProfileSnapshot | None:
    from hyperion.data_versions import lock_account

    await lock_account(session, steam_id, expected_auth_generation)
    row = await session.scalar(
        select(ProfileSnapshotRow)
        .where(
            ProfileSnapshotRow.steam_id == steam_id,
            ProfileSnapshotRow.auth_generation == expected_auth_generation,
        )
        .order_by(ProfileSnapshotRow.created_at.desc())
        .limit(1)
    )
    return await _hydrate(session, row) if row else None


async def get_profile_affinity(
    session: AsyncSession,
    steam_id: int,
    snapshot: ProfileSnapshot,
    *,
    expected_auth_generation: UUID,
) -> AffinityProjection:
    """Hydrate retained public features/current testimony; R1 owns pure projection."""
    from hyperion.catalog.encoder import verified_encoder_version
    from hyperion.data_versions import AccountChanged, lock_account
    from hyperion.profile.affinity import project_affinity
    from hyperion.recommender.tag_idf import get_tag_idf

    await lock_account(session, steam_id, expected_auth_generation)
    owner = await session.scalar(
        select(ProfileSnapshotRow.id).where(
            ProfileSnapshotRow.id == snapshot.snapshot_id,
            ProfileSnapshotRow.steam_id == steam_id,
            ProfileSnapshotRow.auth_generation == expected_auth_generation,
        )
    )
    if owner is None or snapshot.profile.steam_id != steam_id:
        raise AccountChanged("account_changed")
    from hyperion.models.owned_game import OwnedGame
    from hyperion.profile.connected import current_recent_sources, load_connected_history
    from hyperion.profile.external import current_external_sources

    connected = await load_connected_history(session, steam_id, expected_auth_generation)
    steam_games = (
        await session.scalars(select(OwnedGame).where(OwnedGame.steam_id == steam_id))
    ).all()
    now = datetime.now(UTC)
    active_sources = current_recent_sources(
        snapshot.source_contributions, steam_games, connected, now
    )
    external = current_external_sources(
        snapshot.profile.external_sources, connected.native_games, now
    )
    hashes = [source.feature_hash for source in active_sources]
    from hyperion.catalog.store import load_public_features

    features = await load_public_features(session, hashes)
    states = await list_game_states(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    return project_affinity(
        active_sources,
        features,
        external_sources=external,
        game_states=states,
        preferences=await get_preferences(
            session, steam_id, expected_auth_generation=expected_auth_generation
        ),
        expected_encoder_version=verified_encoder_version(),
        tag_idf=await get_tag_idf(session),
    )
