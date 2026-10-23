"""Caller-owned ingestion transactions. Failed stages never clear last-good fields."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.feature_contracts import make_encoder_input
from hyperion.catalog.identities import assign_catalog_identities
from hyperion.data_versions import bump_catalog_version, get_catalog_version, get_data_versions
from hyperion.ingestion.errors import SteamApiError
from hyperion.ingestion.parsers import (
    AchievementPctRow,
    AchievementRow,
    OwnedGameRow,
    PlayerSummaryRow,
)
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_summary import PlayerSummary
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.models.recommendation_event import ActivityObservation


async def write_ingestion(
    session: AsyncSession,
    snapshot_at: datetime,
    owned: list[OwnedGameRow],
    recent: dict[int, int] | None,
    summary: PlayerSummaryRow | None,
    *,
    write_snapshot: bool = True,
    snapshot_app_ids: frozenset[int] | None = None,
    steam_id: int | None = None,
) -> None:
    selected = (
        steam_id
        if steam_id is not None
        else (summary.steam_id if summary else (owned[0].steam_id if owned else None))
    )
    if selected is None:
        raise SteamApiError("missing ingestion identity")
    if any(g.steam_id != selected for g in owned) or (
        summary is not None and summary.steam_id != selected
    ):
        raise SteamApiError("mismatched ingestion identity")
    if summary is not None:
        values = {
            "steam_id": selected,
            "persona_name": summary.persona_name,
            "avatar_url": summary.avatar_url,
            "profile_url": summary.profile_url,
            "last_logoff": summary.last_logoff,
            "updated_at": snapshot_at,
        }
        stmt = pg_insert(PlayerSummary).values(**values)
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["steam_id"],
                set_={k: getattr(stmt.excluded, k) for k in values if k != "steam_id"},
            )
        )
    if owned:
        values_games = [
            {
                "steam_id": selected,
                "app_id": g.app_id,
                "playtime_forever": g.playtime_forever,
                "playtime_windows_forever": g.playtime_windows_forever,
                "playtime_mac_forever": g.playtime_mac_forever,
                "playtime_linux_forever": g.playtime_linux_forever,
                "playtime_deck_forever": g.playtime_deck_forever,
                "playtime_2weeks": recent.get(g.app_id, 0) if recent is not None else None,
                "rtime_last_played": g.rtime_last_played,
                "updated_at": snapshot_at,
            }
            for g in owned
        ]
        stmt = pg_insert(OwnedGame).values(values_games)
        updates = {
            k: getattr(stmt.excluded, k)
            for k in values_games[0]
            if k not in ("steam_id", "app_id") and not (k == "playtime_2weeks" and recent is None)
        }
        await session.execute(
            stmt.on_conflict_do_update(index_elements=["steam_id", "app_id"], set_=updates)
        )
        if write_snapshot:
            snapshots = [
                {
                    "steam_id": selected,
                    "app_id": g.app_id,
                    "snapshot_at": snapshot_at,
                    "playtime_forever": g.playtime_forever,
                    "playtime_2weeks": recent.get(g.app_id, 0) if recent is not None else None,
                    "rtime_last_played": g.rtime_last_played,
                }
                for g in owned
                if snapshot_app_ids is None or g.app_id in snapshot_app_ids
            ]
            if snapshots:
                await session.execute(
                    pg_insert(PlaytimeSnapshot).values(snapshots).on_conflict_do_nothing()
                )
    if recent is not None:
        await session.execute(
            update(OwnedGame).where(OwnedGame.steam_id == selected).values(playtime_2weeks=0)
        )
        for app_id, minutes in recent.items():
            await session.execute(
                update(OwnedGame)
                .where(OwnedGame.steam_id == selected, OwnedGame.app_id == app_id)
                .values(playtime_2weeks=minutes)
            )


async def reconcile_library(
    session: AsyncSession,
    steam_id: int,
    owned: list[OwnedGameRow],
    job_id: UUID,
    observed_at: datetime,
    *,
    expected_auth_generation: UUID,
) -> list[int]:
    """Only call with a validated complete unfiltered import. Retain history separately."""
    if any(row.steam_id != steam_id for row in owned):
        raise SteamApiError("mismatched ingestion identity")
    versions = await get_data_versions(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    previous = await session.scalar(
        select(LibraryMembershipSnapshot)
        .where(
            LibraryMembershipSnapshot.steam_id == steam_id,
            LibraryMembershipSnapshot.auth_generation == expected_auth_generation,
            LibraryMembershipSnapshot.complete.is_(True),
        )
        .order_by(LibraryMembershipSnapshot.revision.desc())
        .limit(1)
    )
    # Checkpoint replay is idempotent even if its caller repeats a commit.
    existing = await session.scalar(
        select(LibraryMembershipSnapshot).where(
            LibraryMembershipSnapshot.steam_id == steam_id,
            LibraryMembershipSnapshot.auth_generation == expected_auth_generation,
            LibraryMembershipSnapshot.source_job_id == job_id,
        )
    )
    if existing:
        return []
    admitted = []
    for row in sorted(owned, key=lambda g: g.app_id):
        name = row.name or f"Steam app {row.app_id}"
        inserted = await session.scalar(
            pg_insert(CatalogGame)
            .values(
                app_id=row.app_id,
                name=name,
                metadata_status="minimal",
                canonical_input_hash=make_encoder_input(name, ()).input_hash,
            )
            .on_conflict_do_nothing(index_elements=["app_id"])
            .returning(CatalogGame.app_id)
        )
        if inserted is not None:
            admitted.append(row.app_id)
    if admitted:
        # Newly admitted rows receive Hyperion identities in this transaction.
        await assign_catalog_identities(session, admitted)
        await bump_catalog_version(session)
    old_rows = list(
        (
            await session.scalars(
                select(CurrentLibraryMembership).where(
                    CurrentLibraryMembership.steam_id == steam_id,
                    CurrentLibraryMembership.auth_generation == expected_auth_generation,
                )
            )
        ).all()
    )
    old = {row.app_id: row for row in old_rows}
    prior_present = {row.app_id for row in old_rows if row.present}
    revision = versions.ownership_revision + 1
    snapshot = LibraryMembershipSnapshot(
        id=uuid4(),
        steam_id=steam_id,
        auth_generation=expected_auth_generation,
        revision=revision,
        complete=True,
        request_app_ids=None,
        include_played_free_games=True,
        game_count=len(owned),
        source_job_id=job_id,
        observed_at=observed_at,
    )
    session.add(snapshot)
    await session.flush()
    present = {row.app_id for row in owned}
    for membership in old_rows:
        membership.present = membership.app_id in present
        membership.revision = revision
        membership.reconciled_snapshot_id = snapshot.id
        if membership.present:
            membership.last_seen_snapshot_id = snapshot.id
    prior_rows = {
        row.app_id: row
        for row in (
            await session.scalars(select(OwnedGame).where(OwnedGame.steam_id == steam_id))
        ).all()
    }
    snapshot_max = {
        app: value
        for app, value in (
            await session.execute(
                select(PlaytimeSnapshot.app_id, func.max(PlaytimeSnapshot.playtime_forever))
                .where(PlaytimeSnapshot.steam_id == steam_id)
                .group_by(PlaytimeSnapshot.app_id)
            )
        ).all()
    }
    # Expiring observations constrain emission but cannot substitute for durable anchors.
    highwater = dict(snapshot_max)
    for app, value in (
        await session.execute(
            select(ActivityObservation.app_id, func.max(ActivityObservation.after_value))
            .where(
                ActivityObservation.steam_id == steam_id,
                ActivityObservation.auth_generation == expected_auth_generation,
                ActivityObservation.kind == "playtime_increased",
                ActivityObservation.source_job_id != job_id,
            )
            .group_by(ActivityObservation.app_id)
        )
    ).all():
        highwater[app] = max(highwater.get(app, 0), value)
    for item in owned:
        prior = prior_rows.get(item.app_id)
        before = max(highwater.get(item.app_id, 0), prior.playtime_forever if prior else 0)
        # Capture retained legacy evidence before the latest provider counter overwrites
        # it. updated_at is recorded provenance, not a claimed play-session timestamp.
        if prior is not None and prior.playtime_forever > snapshot_max.get(item.app_id, -1):
            await session.execute(
                pg_insert(PlaytimeSnapshot)
                .values(
                    steam_id=steam_id,
                    app_id=item.app_id,
                    snapshot_at=prior.updated_at,
                    playtime_forever=prior.playtime_forever,
                    playtime_2weeks=prior.playtime_2weeks,
                    rtime_last_played=prior.rtime_last_played,
                )
                .on_conflict_do_nothing()
            )
        # First-ledger and newly encountered app values need a durable anchor even
        # between weekly samples; this timestamp is the actual capture clock.
        if previous is None or item.app_id not in old:
            await session.execute(
                pg_insert(PlaytimeSnapshot)
                .values(
                    steam_id=steam_id,
                    app_id=item.app_id,
                    snapshot_at=observed_at,
                    playtime_forever=item.playtime_forever,
                    rtime_last_played=item.rtime_last_played,
                )
                .on_conflict_do_nothing()
            )
        if (
            previous is not None
            and (prior is not None or item.app_id in highwater)
            and item.playtime_forever > before
        ):
            session.add(
                ActivityObservation(
                    steam_id=steam_id,
                    auth_generation=expected_auth_generation,
                    source_job_id=job_id,
                    app_id=item.app_id,
                    kind="playtime_increased",
                    before_value=before,
                    after_value=item.playtime_forever,
                    observed_at=observed_at,
                )
            )
        was_present = item.app_id in prior_present
        # Complete prior snapshot gives known absence even without a previous row.
        if previous is not None and not was_present:
            session.add(
                ActivityObservation(
                    steam_id=steam_id,
                    auth_generation=expected_auth_generation,
                    source_job_id=job_id,
                    app_id=item.app_id,
                    kind="ownership_first_seen",
                    before_value=0,
                    after_value=1,
                    observed_at=observed_at,
                )
            )
        if item.app_id not in old:
            session.add(
                CurrentLibraryMembership(
                    steam_id=steam_id,
                    auth_generation=expected_auth_generation,
                    app_id=item.app_id,
                    present=True,
                    revision=revision,
                    last_seen_snapshot_id=snapshot.id,
                    reconciled_snapshot_id=snapshot.id,
                )
            )
    versions.ownership_revision = revision
    await session.flush()
    return admitted


async def upsert_achievements(
    session: AsyncSession, rows: list[AchievementRow], *, observed_at: datetime | None = None
) -> int:
    if not rows:
        return 0
    values = [
        {
            "steam_id": r.steam_id,
            "source": "steam",
            "source_game_key": str(r.app_id),
            "api_name": r.api_name,
            "achieved": r.achieved,
            "unlock_time": r.unlock_time,
            "name": r.name,
            "description": r.description,
            "updated_at": observed_at or datetime.now(UTC),
        }
        for r in rows
    ]
    stmt = pg_insert(PlayerUnlock).values(values)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["steam_id", "source", "source_game_key", "api_name"],
            set_={
                "achieved": stmt.excluded.achieved,
                "unlock_time": stmt.excluded.unlock_time,
                # A payload without text keeps the text an earlier sync observed.
                "name": func.coalesce(stmt.excluded.name, PlayerUnlock.name),
                "description": func.coalesce(stmt.excluded.description, PlayerUnlock.description),
                "updated_at": stmt.excluded.updated_at,
            },
        )
    )
    return len(rows)


async def upsert_achievement_pcts(
    session: AsyncSession, rows: list[AchievementPctRow], *, observed_at: datetime | None = None
) -> int:
    if not rows:
        return 0
    # Serialize shared source publication with final profile input checks. Timestamps
    # alone do not change scoring inputs; meaningful percentage changes do.
    await get_catalog_version(session, lock=True)
    changed = False
    for source in sorted(rows, key=lambda r: (r.app_id, r.api_name)):
        captured = source.observed_at or observed_at or datetime.now(UTC)
        if captured.utcoffset() is None:
            raise ValueError("observation timestamp must be timezone aware")
        row = await session.get(
            GameAchievementPct, (source.app_id, source.api_name), populate_existing=True
        )
        if row is None:
            session.add(
                GameAchievementPct(
                    app_id=source.app_id,
                    api_name=source.api_name,
                    percent=source.percent,
                    updated_at=captured,
                )
            )
            changed = True
        elif captured >= row.updated_at:
            changed = changed or row.percent != source.percent
            row.percent = source.percent
            row.updated_at = captured
    if changed:
        await bump_catalog_version(session)
    await session.flush()
    return len(rows)
