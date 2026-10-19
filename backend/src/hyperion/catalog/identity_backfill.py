"""Explicit, rerunnable identity backfill and read-only coverage report.

The public catalog pass is one transaction. Each PSN connection is then minted
in its own account-locked transaction; a changed account is skipped and counted.
Output is aggregate counts only: no names, provider IDs or account identifiers.
"""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.catalog.identities import assign_catalog_identities
from hyperion.data_versions import AccountChanged, lock_account
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_identity import (
    CatalogGameIdentity,
    HyperionGame,
    HyperionProviderRef,
    HyperionRelease,
)
from hyperion.models.psn import PsnConnection, PsnSourceIdentity
from hyperion.psn.identities import mint_source_identities


async def identity_report(session: AsyncSession) -> dict[str, int]:
    """Read-only aggregate coverage of public identities and private source identities."""
    report = {
        "catalog_rows_total": await session.scalar(select(func.count()).select_from(CatalogGame)),
        "catalog_rows_with_identity": await session.scalar(
            select(func.count()).select_from(CatalogGameIdentity)
        ),
        "catalog_rows_without_release": await session.scalar(
            select(func.count())
            .select_from(CatalogGameIdentity)
            .where(~exists().where(HyperionRelease.catalog_app_id == CatalogGameIdentity.app_id))
        ),
        "games": await session.scalar(select(func.count()).select_from(HyperionGame)),
        "psn_source_identities": await session.scalar(
            select(func.count()).select_from(PsnSourceIdentity)
        ),
    }
    for platform, count in await session.execute(
        select(HyperionRelease.platform, func.count()).group_by(HyperionRelease.platform)
    ):
        report[f"releases_{platform.lower()}"] = count
    for provider, namespace, count in await session.execute(
        select(HyperionProviderRef.provider, HyperionProviderRef.namespace, func.count()).group_by(
            HyperionProviderRef.provider, HyperionProviderRef.namespace
        )
    ):
        report[f"references_{provider}_{namespace}"] = count
    return {key: int(value or 0) for key, value in sorted(report.items())}


async def backfill_identities(factory: async_sessionmaker[AsyncSession]) -> dict[str, int]:
    async with factory.begin() as session:
        result = await assign_catalog_identities(session)
        with_identity = await session.scalar(select(func.count()).select_from(CatalogGameIdentity))
    async with factory() as session:
        connections = (
            await session.execute(
                select(
                    PsnConnection.id, PsnConnection.steam_id, PsnConnection.auth_generation
                ).order_by(PsnConnection.id)
            )
        ).all()
    created = skipped = 0
    for connection_id, owner, generation in connections:
        try:
            async with factory.begin() as session:
                await lock_account(session, owner, expected_auth_generation=generation)
                created += await mint_source_identities(session, owner, generation, connection_id)
        except AccountChanged:
            skipped += 1
    return {
        **asdict(result),
        "catalog_rows_with_identity": int(with_identity or 0),
        "psn_connections": len(connections),
        "psn_connections_skipped": skipped,
        "psn_source_identities_created": created,
    }
